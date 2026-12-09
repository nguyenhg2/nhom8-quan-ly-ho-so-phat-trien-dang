from fastapi import APIRouter, Depends

from ..repositories.database import all_rows, connect, transaction
from ..services.validation import as_int, text
from ..services.workflow import audit, fail
from .auth import csrf, role, session

router = APIRouter()


@router.get("/api/inspections")
def inspections(user: dict = Depends(session)):
    role(user, "kiemtra", "tochuc")
    with connect() as connection:
        return all_rows(
            connection.cursor().execute(
                "SELECT k.Id,k.DsNguonId,k.KetQua,k.NoiDung,k.NgayTao,u.HoTen AS NguoiKiemTra,d.TenDot,d.DonVi "
                "FROM KETQUADOICHIEU k JOIN NGUOIDUNG u ON u.Id=k.NguoiKiemTraId "
                "JOIN DSNGUON d ON d.Id=k.DsNguonId ORDER BY k.Id DESC"
            )
        )


@router.post("/api/inspections")
def record_inspection(data: dict, user: dict = Depends(csrf)):
    role(user, "kiemtra")
    identity = as_int(data, "DsNguonId")
    result = text(data, "KetQua", 30)
    note = text(data, "NoiDung", 1000)
    if result not in ("Khớp dữ liệu", "Có sai lệch"):
        fail("Kết quả đối chiếu không hợp lệ")
    with transaction() as connection:
        cursor = connection.cursor()
        if not cursor.execute(
            "SELECT 1 FROM DSNGUON WITH (UPDLOCK,HOLDLOCK) WHERE Id=? AND TrangThaiDuyet=3",
            identity,
        ).fetchone():
            fail("Chỉ đối chiếu danh sách đã thông qua", 409)
        cursor.execute(
            "INSERT KETQUADOICHIEU(DsNguonId,NguoiKiemTraId,KetQua,NoiDung) OUTPUT inserted.Id VALUES(?,?,?,?)",
            identity,
            user["Id"],
            result,
            note,
        )
        record_id = cursor.fetchone()[0]
        audit(
            cursor,
            user,
            "INSPECT",
            "DSNGUON",
            str(identity),
            f"{result}: {note}"[:1000],
        )
    return {"ok": True, "id": record_id}
