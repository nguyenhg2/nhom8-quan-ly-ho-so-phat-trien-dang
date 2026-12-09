from datetime import date
from ..repositories.database import all_rows, one_row
from .validation import REVIEW_RANK, school_year, fail, completed_period


def period_window(year, semester):
    school_year(year)
    if semester not in (1, 2):
        fail("Học kỳ xét phải là 1 hoặc 2")
    start = int(year[:4])
    periods = []
    for _ in range(3):
        periods.append(dict(NamHoc=f"{start}-{start + 1}", HocKy=semester))
        if semester == 2:
            semester = 1
        else:
            start -= 1
            semester = 2
    return periods


def assess(cursor, year, user, unit=None, semester=1, end_period=None):
    school_year(year)
    if semester not in (1, 2):
        fail("Học kỳ xét phải là 1 hoặc 2")
    latest = completed_period()
    limit = (latest["NamHoc"], latest["HocKy"])
    ending = end_period or min((year, semester), limit)
    if ending > limit:
        fail("Danh sách đang sử dụng kết quả của học kỳ chưa kết thúc")
    periods = period_window(*ending)
    if user["MaNhom"] in ("canbo", "chiuy"):
        unit = user["PhamViDonVi"]
    criteria = one_row(
        cursor.execute(
            "SELECT TOP 1 * FROM TIEUCHIXET WHERE NamHoc=? AND TrangThaiDuyet=3 ORDER BY Id DESC",
            year,
        )
    )
    records = all_rows(
        cursor.execute(
            "SELECT h.MaHV,h.HoTen,h.DonVi,h.Lop,h.KhoaHoc,"
            "(SELECT MAX(KyLuatDen) FROM KETQUAHTRL WHERE MaHV=h.MaHV) AS KyLuatDen,"
            "CASE WHEN EXISTS(SELECT 1 FROM CT_DSNGUON c JOIN DSNGUON d ON d.Id=c.DsNguonId WHERE c.MaHV=h.MaHV AND d.NamHoc=? AND d.TrangThaiDuyet=3) THEN 1 ELSE 0 END AS TrongNguon,"
            "CASE WHEN EXISTS(SELECT 1 FROM GIAYCNBD WHERE MaHV=h.MaHV) THEN 1 ELSE 0 END AS DaBoiDuong "
            "FROM HOCVIEN h WHERE (? IS NULL OR h.DonVi=?)",
            year,
            unit,
            unit,
        )
    )
    clauses = " OR ".join("(k.NamHoc=? AND k.HocKy=?)" for _ in periods)
    args = [
        value for period in periods for value in (period["NamHoc"], period["HocKy"])
    ]
    scores = all_rows(
        cursor.execute(
            "SELECT k.MaHV,k.NamHoc,k.HocKy,k.DiemTB,k.DiemChiHuy,k.XepLoaiRL FROM KETQUAHTRL k JOIN HOCVIEN h ON h.MaHV=k.MaHV "
            f"WHERE ({clauses}) AND (? IS NULL OR h.DonVi=?)",
            *args,
            unit,
            unit,
        )
    )
    by_key = {(x["MaHV"], x["NamHoc"], x["HocKy"]): x for x in scores}
    groups = {}

    def group_for(name):
        return groups.setdefault(
            name,
            dict(
                DonVi=name,
                SoHocVien=0,
                DuDieuKien=0,
                TrongNguon=0,
                DaBoiDuong=0,
                ChiTieu=0,
                CoTheBoSung=0,
            ),
        )

    for item in records:
        window = [
            {
                **period,
                **by_key.get((item["MaHV"], period["NamHoc"], period["HocKy"]), {}),
            }
            for period in periods
        ]
        available = [x for x in window if "DiemTB" in x]
        item["HocKyXet"] = window
        item["SoHocKy"] = len(available)
        item["DiemTB"] = (
            round(sum(x["DiemTB"] for x in available) / 3, 2)
            if len(available) == 3
            else None
        )
        item["DiemChiHuy"] = min(
            (x["DiemChiHuy"] or 0 for x in available), default=None
        )
        item["XepLoaiRL"] = min(
            (x["XepLoaiRL"] for x in available),
            key=lambda x: REVIEW_RANK.get(x, -1),
            default=None,
        )
        item["DiemTruoc"] = window[1].get("DiemTB")
        newest = window[0].get("DiemTB")
        item["GiamDiem"] = (
            newest is not None
            and item["DiemTruoc"] is not None
            and item["DiemTruoc"] - newest > 0.5
        )
        reasons = []
        if not criteria:
            reasons.append("Chưa có tiêu chí đã thông qua")
        if len(available) < 3:
            reasons.append(f"Chưa đủ 3 học kỳ gần nhất ({len(available)}/3)")
        if criteria:
            for result in available:
                label = f"HK{result['HocKy']} · {result['NamHoc']}"
                if result["DiemTB"] < criteria["DiemToiThieu"]:
                    reasons.append(label + ": kết quả học tập dưới ngưỡng")
                if (
                    result["DiemChiHuy"] is None
                    or result["DiemChiHuy"] < criteria["DiemChiHuyToiThieu"]
                ):
                    reasons.append(label + ": đánh giá 508 thiếu hoặc dưới ngưỡng")
                if REVIEW_RANK.get(result["XepLoaiRL"], -1) < REVIEW_RANK.get(
                    criteria["XepLoaiRLToiThieu"], 99
                ):
                    reasons.append(label + ": rèn luyện dưới ngưỡng")
        if item["KyLuatDen"] and item["KyLuatDen"] >= date.today().isoformat():
            reasons.append("Còn thời hạn kỷ luật")
        item["eligible"] = not reasons
        item["LyDo"] = "; ".join(reasons) or "Cả 3 học kỳ đều đạt tiêu chí"
        group = group_for(item["DonVi"])
        group["SoHocVien"] += 1
        group["DuDieuKien"] += int(item["eligible"])
        group["TrongNguon"] += item["TrongNguon"]
        group["DaBoiDuong"] += item["DaBoiDuong"]
        group["CoTheBoSung"] += int(item["eligible"] and not item["TrongNguon"])
    targets = all_rows(
        cursor.execute(
            "SELECT DonVi,SUM(ChiTieuNguon) AS ChiTieu FROM KEHOACHPTD WHERE NamHoc=? AND TrangThaiDuyet=3 AND (? IS NULL OR DonVi=?) GROUP BY DonVi",
            year,
            unit,
            unit,
        )
    )
    for target in targets:
        group_for(target["DonVi"])["ChiTieu"] = target["ChiTieu"]
    for group in groups.values():
        group["ConThieu"] = max(0, group["ChiTieu"] - group["TrongNguon"])
        group["DeXuat"] = min(group["ConThieu"], group.pop("CoTheBoSung"))
    records.sort(
        key=lambda x: (
            not x["eligible"],
            -(x["DiemTB"] or 0),
            -(x["DiemChiHuy"] or 0),
            -REVIEW_RANK.get(x["XepLoaiRL"], -1),
            x["MaHV"],
        )
    )
    return dict(
        criteria=criteria,
        periods=periods,
        items=records,
        summary=sorted(groups.values(), key=lambda x: x["DonVi"]),
    )


STATUS_LABELS = {0: "Chờ xét", 2: "Cần điều chỉnh", 3: "Đã thông qua"}


def _pct(part: int, total: int) -> float:
    return round(part * 100.0 / total, 1) if total > 0 else 0.0


def build_report_data(cursor, year, user, unit=None, semester=1):
    result = assess(cursor, year, user, unit, semester)
    scoped_unit = user["PhamViDonVi"] if user["MaNhom"] in ("canbo", "chiuy") else unit
    today = date.today().isoformat()
    criteria = result["criteria"]
    items = result["items"]

    unit_extras = {}
    class_groups = {}
    reason_counts = {
        "Chưa có tiêu chí đã thông qua": 0,
        "Chưa đủ 3 học kỳ gần nhất": 0,
        "Kết quả học tập dưới ngưỡng": 0,
        "Đánh giá 508 thiếu hoặc dưới ngưỡng": 0,
        "Xếp loại rèn luyện dưới ngưỡng": 0,
        "Còn thời hạn kỷ luật": 0,
    }
    failed_total = 0

    for item in items:
        is_disciplined = bool(item["KyLuatDen"] and item["KyLuatDen"] >= today)
        is_ready_new = bool(item["eligible"] and not item["TrongNguon"])
        is_drop = bool(item["GiamDiem"])

        u_extra = unit_extras.setdefault(
            item["DonVi"],
            dict(DatChuaVaoNguon=0, GiamDiem=0, ConKyLuat=0),
        )
        u_extra["DatChuaVaoNguon"] += int(is_ready_new)
        u_extra["GiamDiem"] += int(is_drop)
        u_extra["ConKyLuat"] += int(is_disciplined)

        cls_key = (item["DonVi"], item["KhoaHoc"], item["Lop"])
        cls = class_groups.setdefault(
            cls_key,
            dict(
                DonVi=item["DonVi"],
                KhoaHoc=item["KhoaHoc"],
                Lop=item["Lop"],
                SoHocVien=0,
                DuDieuKien=0,
                ChuaDuDieuKien=0,
                DatChuaVaoNguon=0,
                TrongNguon=0,
                DaBoiDuong=0,
                GiamDiem=0,
                ConKyLuat=0,
            ),
        )
        cls["SoHocVien"] += 1
        cls["DuDieuKien"] += int(item["eligible"])
        cls["ChuaDuDieuKien"] += int(not item["eligible"])
        cls["DatChuaVaoNguon"] += int(is_ready_new)
        cls["TrongNguon"] += int(item["TrongNguon"])
        cls["DaBoiDuong"] += int(item["DaBoiDuong"])
        cls["GiamDiem"] += int(is_drop)
        cls["ConKyLuat"] += int(is_disciplined)

        if not item["eligible"]:
            failed_total += 1
            available = [x for x in item["HocKyXet"] if "DiemTB" in x]
            if not criteria:
                reason_counts["Chưa có tiêu chí đã thông qua"] += 1
            if len(available) < 3:
                reason_counts["Chưa đủ 3 học kỳ gần nhất"] += 1
            if criteria:
                if any(x["DiemTB"] < criteria["DiemToiThieu"] for x in available):
                    reason_counts["Kết quả học tập dưới ngưỡng"] += 1
                if any(
                    x["DiemChiHuy"] is None
                    or x["DiemChiHuy"] < criteria["DiemChiHuyToiThieu"]
                    for x in available
                ):
                    reason_counts["Đánh giá 508 thiếu hoặc dưới ngưỡng"] += 1
                if any(
                    REVIEW_RANK.get(x["XepLoaiRL"], -1)
                    < REVIEW_RANK.get(criteria["XepLoaiRLToiThieu"], 99)
                    for x in available
                ):
                    reason_counts["Xếp loại rèn luyện dưới ngưỡng"] += 1
            if is_disciplined:
                reason_counts["Còn thời hạn kỷ luật"] += 1

    summary = []
    for row in result["summary"]:
        extra = unit_extras.get(
            row["DonVi"], dict(DatChuaVaoNguon=0, GiamDiem=0, ConKyLuat=0)
        )
        enriched = {
            **row,
            "ChuaDuDieuKien": row["SoHocVien"] - row["DuDieuKien"],
            "DatChuaVaoNguon": extra["DatChuaVaoNguon"],
            "GiamDiem": extra["GiamDiem"],
            "ConKyLuat": extra["ConKyLuat"],
            "TyLeDuDieuKien": _pct(row["DuDieuKien"], row["SoHocVien"]),
            "TyLeDatChiTieu": _pct(row["TrongNguon"], row["ChiTieu"]),
            "TyLeBoiDuong": _pct(row["DaBoiDuong"], row["TrongNguon"]),
        }
        summary.append(enriched)

    summary_total = dict(
        DonVi="Tổng cộng",
        SoHocVien=sum(x["SoHocVien"] for x in summary),
        DuDieuKien=sum(x["DuDieuKien"] for x in summary),
        ChuaDuDieuKien=sum(x["ChuaDuDieuKien"] for x in summary),
        DatChuaVaoNguon=sum(x["DatChuaVaoNguon"] for x in summary),
        TrongNguon=sum(x["TrongNguon"] for x in summary),
        DaBoiDuong=sum(x["DaBoiDuong"] for x in summary),
        ChiTieu=sum(x["ChiTieu"] for x in summary),
        ConThieu=sum(x["ConThieu"] for x in summary),
        DeXuat=sum(x["DeXuat"] for x in summary),
        GiamDiem=sum(x["GiamDiem"] for x in summary),
        ConKyLuat=sum(x["ConKyLuat"] for x in summary),
    )
    summary_total["TyLeDuDieuKien"] = _pct(
        summary_total["DuDieuKien"], summary_total["SoHocVien"]
    )
    summary_total["TyLeDatChiTieu"] = _pct(
        summary_total["TrongNguon"], summary_total["ChiTieu"]
    )
    summary_total["TyLeBoiDuong"] = _pct(
        summary_total["DaBoiDuong"], summary_total["TrongNguon"]
    )

    by_class = []
    for key in sorted(class_groups):
        row = class_groups[key]
        row["TyLeDuDieuKien"] = _pct(row["DuDieuKien"], row["SoHocVien"])
        by_class.append(row)

    class_total = dict(
        DonVi="Tổng cộng",
        KhoaHoc="",
        Lop="",
        SoHocVien=sum(x["SoHocVien"] for x in by_class),
        DuDieuKien=sum(x["DuDieuKien"] for x in by_class),
        ChuaDuDieuKien=sum(x["ChuaDuDieuKien"] for x in by_class),
        DatChuaVaoNguon=sum(x["DatChuaVaoNguon"] for x in by_class),
        TrongNguon=sum(x["TrongNguon"] for x in by_class),
        DaBoiDuong=sum(x["DaBoiDuong"] for x in by_class),
        GiamDiem=sum(x["GiamDiem"] for x in by_class),
        ConKyLuat=sum(x["ConKyLuat"] for x in by_class),
    )
    class_total["TyLeDuDieuKien"] = _pct(
        class_total["DuDieuKien"], class_total["SoHocVien"]
    )

    source_lists = all_rows(
        cursor.execute(
            "SELECT d.Id,d.TenDot,d.DonVi,d.NamHoc,d.HocKyXet,d.NgayLap,"
            "COUNT(c.MaHV) AS SoHocVien,d.TrangThaiDuyet,d.NgayDuyet,d.YKien "
            "FROM DSNGUON d LEFT JOIN CT_DSNGUON c ON c.DsNguonId=d.Id "
            "WHERE d.NamHoc=? AND (? IS NULL OR d.DonVi=?) "
            "GROUP BY d.Id,d.TenDot,d.DonVi,d.NamHoc,d.HocKyXet,d.NgayLap,d.TrangThaiDuyet,d.NgayDuyet,d.YKien "
            "ORDER BY d.DonVi,d.HocKyXet,d.Id",
            year,
            scoped_unit,
            scoped_unit,
        )
    )
    for item in source_lists:
        item["TrangThaiTen"] = STATUS_LABELS.get(item["TrangThaiDuyet"], "Không rõ")

    failure_reasons = [
        dict(
            LyDo=reason,
            SoHocVien=count,
            TyLe=_pct(count, failed_total),
        )
        for reason, count in reason_counts.items()
        if count > 0
    ]
    failure_reasons.sort(key=lambda x: (-x["SoHocVien"], x["LyDo"]))

    return dict(
        meta=dict(
            NamHoc=year,
            HocKyXet=semester,
            PhamViDonVi=scoped_unit or "Toàn Học viện",
            NguoiLap=user.get("HoTen") or user.get("TenDangNhap") or "",
            NgayXuat=today,
            TongChuaDat=failed_total,
        ),
        criteria=criteria,
        periods=result["periods"],
        summary=summary,
        summary_total=summary_total,
        by_class=by_class,
        class_total=class_total,
        source_lists=source_lists,
        failure_reasons=failure_reasons,
    )
