"""Explain source eligibility and compare it with approved targets."""

from datetime import date
from ..repositories.database import all_rows, one_row
from .workflow import REVIEW_RANK


def assess(cursor, year, user, unit=None):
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
            "SELECT h.MaHV,h.HoTen,h.DonVi,h.Lop,k.DiemTB,k.DiemChiHuy,k.XepLoaiRL,k.HocKy,"
            "(SELECT MAX(KyLuatDen) FROM KETQUAHTRL WHERE MaHV=h.MaHV) AS KyLuatDen,"
            "(SELECT TOP 1 DiemTB FROM KETQUAHTRL WHERE MaHV=h.MaHV AND (NamHoc<k.NamHoc OR (NamHoc=k.NamHoc AND HocKy<k.HocKy)) ORDER BY NamHoc DESC,HocKy DESC) AS DiemTruoc,"
            "CASE WHEN EXISTS(SELECT 1 FROM CT_DSNGUON c JOIN DSNGUON d ON d.Id=c.DsNguonId WHERE c.MaHV=h.MaHV AND d.NamHoc=? AND d.TrangThaiDuyet=3) THEN 1 ELSE 0 END AS TrongNguon,"
            "CASE WHEN EXISTS(SELECT 1 FROM GIAYCNBD WHERE MaHV=h.MaHV) THEN 1 ELSE 0 END AS DaBoiDuong "
            "FROM HOCVIEN h OUTER APPLY(SELECT TOP 1 * FROM KETQUAHTRL WHERE MaHV=h.MaHV AND NamHoc=? ORDER BY HocKy DESC) k "
            "WHERE (? IS NULL OR h.DonVi=?)",
            year,
            year,
            unit,
            unit,
        )
    )
    groups = {}
    for item in records:
        reasons = []
        if not criteria:
            reasons.append("Chưa có tiêu chí đã duyệt")
        elif item["DiemTB"] is None:
            reasons.append("Chưa có kết quả học tập")
        else:
            if item["DiemTB"] < criteria["DiemToiThieu"]:
                reasons.append("Điểm học tập dưới tiêu chí")
            if (item["DiemChiHuy"] or 0) < criteria["DiemChiHuyToiThieu"]:
                reasons.append("Điểm chỉ huy dưới tiêu chí hoặc còn thiếu")
            if REVIEW_RANK.get(item["XepLoaiRL"], -1) < REVIEW_RANK.get(
                criteria["XepLoaiRLToiThieu"], 99
            ):
                reasons.append("Rèn luyện dưới tiêu chí")
        if item["KyLuatDen"] and item["KyLuatDen"] >= date.today().isoformat():
            reasons.append("Còn thời hạn kỷ luật")
        item["eligible"] = not reasons
        item["LyDo"] = "; ".join(reasons) or "Đạt đủ các tiêu chí"
        item["GiamDiem"] = (
            item["DiemTruoc"] is not None
            and item["DiemTB"] is not None
            and item["DiemTruoc"] - item["DiemTB"] > 0.5
        )
        group = groups.setdefault(
            item["DonVi"],
            dict(
                DonVi=item["DonVi"],
                SoHocVien=0,
                DuDieuKien=0,
                TrongNguon=0,
                DaBoiDuong=0,
                ChiTieu=0,
            ),
        )
        group["SoHocVien"] += 1
        group["DuDieuKien"] += int(item["eligible"])
        group["TrongNguon"] += item["TrongNguon"]
        group["DaBoiDuong"] += item["DaBoiDuong"]
    for target in all_rows(
        cursor.execute(
            "SELECT DonVi,SUM(ChiTieuNguon) AS ChiTieu FROM KEHOACHPTD WHERE NamHoc=? AND TrangThaiDuyet=3 AND (? IS NULL OR DonVi=?) GROUP BY DonVi",
            year,
            unit,
            unit,
        )
    ):
        group = groups.setdefault(
            target["DonVi"],
            dict(
                DonVi=target["DonVi"],
                SoHocVien=0,
                DuDieuKien=0,
                TrongNguon=0,
                DaBoiDuong=0,
                ChiTieu=0,
            ),
        )
        group["ChiTieu"] = target["ChiTieu"]
    for group in groups.values():
        group["ConThieu"] = max(0, group["ChiTieu"] - group["TrongNguon"])
        group["DeXuat"] = min(
            group["ConThieu"],
            sum(
                1
                for x in records
                if x["DonVi"] == group["DonVi"]
                and x["eligible"]
                and not x["TrongNguon"]
            ),
        )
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
        items=records,
        summary=sorted(groups.values(), key=lambda x: x["DonVi"]),
    )
