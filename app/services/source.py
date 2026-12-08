from datetime import date
from ..repositories.database import all_rows, one_row
from .validation import REVIEW_RANK, school_year, fail


def period_window(year, semester):
    school_year(year)
    if semester not in (1, 2):
        fail("Học kỳ xét phải là 1 hoặc 2")
    start = int(year[:4])
    periods = []
    for _ in range(3):
        periods.append(dict(NamHoc=f"{start}-{start+1}", HocKy=semester))
        if semester == 2:
            semester = 1
        else:
            start -= 1
            semester = 2
    return periods


def assess(cursor, year, user, unit=None, semester=1):
    periods = period_window(year, semester)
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
                    reasons.append(label + ": điểm học tập dưới ngưỡng")
                if (
                    result["DiemChiHuy"] is None
                    or result["DiemChiHuy"] < criteria["DiemChiHuyToiThieu"]
                ):
                    reasons.append(label + ": điểm chỉ huy thiếu hoặc dưới ngưỡng")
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
