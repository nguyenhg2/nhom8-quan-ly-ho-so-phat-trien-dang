"""Store and read the sensitive parts of a student's biodata."""

from __future__ import annotations

from datetime import date

from fastapi import HTTPException

from .database import all_rows, one_row

# The student code authenticates each encrypted value. This prevents a ciphertext
# copied to another student's record from being decrypted there.
ENCRYPT = (
    "ENCRYPTBYKEY(KEY_GUID('HoSoAES'),CONVERT(NVARCHAR(MAX),?),"
    "1,CONVERT(VARBINARY(128),?))"
)


def save_biodata(
    cursor, student: str, day: date, data: dict, relatives: list[dict], actor: str
) -> None:
    if not relatives:
        raise HTTPException(400, "Lý lịch cần ít nhất một thân nhân")
    for relative in relatives:
        if (
            not isinstance(relative, dict)
            or not relative.get("QuanHe")
            or not relative.get("HoTen")
        ):
            raise HTTPException(400, "Mỗi thân nhân cần quan hệ và họ tên")

    cursor.execute("OPEN SYMMETRIC KEY HoSoAES DECRYPTION BY CERTIFICATE HoSoCert")
    try:
        cursor.execute(
            "INSERT LYLICH(MaHV,NgayNop,QueQuan,DanToc,TonGiao,NoiO,"
            "LichSuBanThan,HoanCanhKinhTe,NguoiTao) OUTPUT inserted.Id "
            f"VALUES(?,?,?,?,{ENCRYPT},{ENCRYPT},{ENCRYPT},{ENCRYPT},?)",
            student,
            day,
            data["QueQuan"],
            data.get("DanToc"),
            data.get("TonGiao"),
            student,
            data.get("NoiO"),
            student,
            data.get("LichSuBanThan"),
            student,
            data.get("HoanCanhKinhTe"),
            student,
            actor,
        )
        biodata_id = cursor.fetchone()[0]

        for relative in relatives:
            cursor.execute(
                "INSERT CT_LYLICH(LyLichId,QuanHe,HoTen,NamSinh,QueQuan,"
                "NgheNghiep,DanToc,TonGiaoTN,NoiO,LichSuChinhTri,HoanCanhKinhTe) "
                f"VALUES(?,?,?,?,?,?,?,{ENCRYPT},{ENCRYPT},{ENCRYPT},{ENCRYPT})",
                biodata_id,
                relative["QuanHe"],
                relative["HoTen"],
                relative.get("NamSinh"),
                relative.get("QueQuan"),
                relative.get("NgheNghiep"),
                relative.get("DanToc"),
                relative.get("TonGiao"),
                student,
                relative.get("NoiO"),
                student,
                relative.get("LichSuChinhTri"),
                student,
                relative.get("HoanCanhKinhTe"),
                student,
            )
    finally:
        cursor.execute("CLOSE SYMMETRIC KEY HoSoAES")


def read_biodata(cursor, student: str) -> tuple[dict | None, list[dict]]:
    """Caller must check the user's role before invoking this function."""
    cursor.execute("OPEN SYMMETRIC KEY HoSoAES DECRYPTION BY CERTIFICATE HoSoCert")
    try:
        biodata = one_row(
            cursor.execute(
                "SELECT QueQuan,DanToc,"
                "CONVERT(NVARCHAR(MAX),DECRYPTBYKEY(TonGiao,1,CONVERT(VARBINARY(128),MaHV))) AS TonGiao,"
                "CONVERT(NVARCHAR(MAX),DECRYPTBYKEY(NoiO,1,CONVERT(VARBINARY(128),MaHV))) AS NoiO,"
                "CONVERT(NVARCHAR(MAX),DECRYPTBYKEY(LichSuBanThan,1,CONVERT(VARBINARY(128),MaHV))) AS LichSuBanThan,"
                "CONVERT(NVARCHAR(MAX),DECRYPTBYKEY(HoanCanhKinhTe,1,CONVERT(VARBINARY(128),MaHV))) AS HoanCanhKinhTe "
                "FROM LYLICH WHERE MaHV=?",
                student,
            )
        )
        relatives = all_rows(
            cursor.execute(
                "SELECT r.QuanHe,r.HoTen,r.NamSinh,r.QueQuan,r.NgheNghiep,r.DanToc,"
                "CONVERT(NVARCHAR(MAX),DECRYPTBYKEY(r.TonGiaoTN,1,CONVERT(VARBINARY(128),l.MaHV))) AS TonGiao,"
                "CONVERT(NVARCHAR(MAX),DECRYPTBYKEY(r.NoiO,1,CONVERT(VARBINARY(128),l.MaHV))) AS NoiO,"
                "CONVERT(NVARCHAR(MAX),DECRYPTBYKEY(r.LichSuChinhTri,1,CONVERT(VARBINARY(128),l.MaHV))) AS LichSuChinhTri,"
                "CONVERT(NVARCHAR(MAX),DECRYPTBYKEY(r.HoanCanhKinhTe,1,CONVERT(VARBINARY(128),l.MaHV))) AS HoanCanhKinhTe "
                "FROM CT_LYLICH r JOIN LYLICH l ON l.Id=r.LyLichId WHERE l.MaHV=? ORDER BY r.Id",
                student,
            )
        )
    finally:
        cursor.execute("CLOSE SYMMETRIC KEY HoSoAES")
    return biodata, relatives
