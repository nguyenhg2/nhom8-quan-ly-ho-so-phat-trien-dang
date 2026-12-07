"""Remove sensitive fields 24 months after a recorded non-admission decision."""

from ..repositories.database import all_rows, transaction
from .workflow import audit


def purge_sensitive(user: dict) -> dict:
    with transaction() as connection:
        cursor = connection.cursor()
        due = all_rows(
            cursor.execute(
                "SELECT MaHV FROM HOSOKETTHUC WITH (UPDLOCK,HOLDLOCK) "
                "WHERE NgayXoaNhayCam IS NULL AND NgayKetThuc<=DATEADD(MONTH,-24,CONVERT(date,DATEADD(HOUR,7,SYSUTCDATETIME()))) "
                "AND NOT EXISTS(SELECT 1 FROM QUYETDINH q WHERE q.MaHV=HOSOKETTHUC.MaHV AND q.Loai=N'Kết nạp') "
                "AND NOT EXISTS(SELECT 1 FROM LEKETNAP l WHERE l.MaHV=HOSOKETTHUC.MaHV)"
            )
        )
        for item in due:
            code = item["MaHV"]
            cursor.execute(
                "UPDATE LYLICH SET DanToc=NULL,TonGiao=NULL,NoiO=NULL,LichSuBanThan=NULL,"
                "HoanCanhKinhTe=NULL,KetLuanThamTra=NULL WHERE MaHV=?",
                code,
            )
            cursor.execute(
                "UPDATE r SET DanToc=NULL,TonGiaoTN=NULL,NoiO=NULL,LichSuChinhTri=NULL,"
                "HoanCanhKinhTe=NULL "
                "FROM CT_LYLICH r JOIN LYLICH l ON l.Id=r.LyLichId WHERE l.MaHV=?",
                code,
            )
            cursor.execute(
                "UPDATE x SET NoiDung=NULL,KetQua=NULL FROM CT_PHIEUXACMINH x "
                "JOIN PHIEUXACMINH p ON p.Id=x.PhieuId WHERE p.MaHV=?",
                code,
            )
            cursor.execute("UPDATE PHIEUXACMINH SET KetQua=NULL WHERE MaHV=?", code)
            cursor.execute(
                "UPDATE KETQUAHTRL SET HinhThucKyLuat=NULL,KyLuatDen=NULL WHERE MaHV=?",
                code,
            )
            cursor.execute(
                "UPDATE HOSOKETTHUC SET NgayXoaNhayCam=SYSUTCDATETIME() WHERE MaHV=?",
                code,
            )
            audit(
                cursor,
                user,
                "PURGE_SENSITIVE",
                "HOCVIEN",
                code,
                "Hồ sơ không kết nạp quá 24 tháng",
            )
    return {"purged": len(due)}
