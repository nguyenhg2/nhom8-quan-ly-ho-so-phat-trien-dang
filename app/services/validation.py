import re
from datetime import date
from decimal import Decimal, InvalidOperation
from fastapi import HTTPException
from ..repositories.database import current_academic_period

REVIEW_RANK = {"Yếu": 0, "Trung bình": 1, "Khá": 2, "Tốt": 3, "Xuất sắc": 4}
LABELS = {
    "MaHV": "Mã học viên",
    "HoTen": "Họ tên",
    "NamHoc": "Năm học",
    "HocKy": "Học kỳ",
    "HocKyXet": "Học kỳ xét",
    "DiemTB": "Kết quả học tập",
    "DiemChiHuy": "Đánh giá 508",
    "XepLoaiRL": "Rèn luyện",
    "TenDot": "Tên đợt",
    "DonVi": "Đơn vị",
    "Lop": "Lớp",
    "KhoaHoc": "Khóa học",
    "NgaySinh": "Ngày sinh",
    "Email": "Email",
    "NgayLap": "Ngày lập",
    "NgayCap": "Ngày cấp",
    "SoGiay": "Số giấy chứng nhận",
    "ChiTieuNguon": "Chỉ tiêu nguồn",
    "TenKeHoach": "Tên kế hoạch",
    "DiemToiThieu": "Kết quả học tập tối thiểu",
    "DiemChiHuyToiThieu": "Đánh giá 508 tối thiểu",
    "XepLoaiRLToiThieu": "Rèn luyện tối thiểu",
    "LyDo": "Lý do",
    "LyDoXuLy": "Lý do xử lý",
    "YKien": "Ý kiến",
    "TenDangNhap": "Tên đăng nhập",
    "MatKhau": "Mật khẩu",
    "PhamViDonVi": "Đơn vị quản lý",
    "NoiDungDeNghi": "Giá trị đề nghị",
    "HetHanTaiKhoan": "Ngày hết hạn tài khoản",
    "NoiDung": "Nội dung đối chiếu",
    "KetQua": "Kết quả",
    "DsNguonId": "Danh sách nguồn",
}


def fail(message, status=400):
    raise HTTPException(status, message)


def value(data, key, required=True):
    item = data.get(key)
    if item is None or isinstance(item, str) and not item.strip():
        if required:
            fail(f"Cần nhập {LABELS.get(key, key).lower()}")
        return None
    return item.strip() if isinstance(item, str) else item


def text(data, key, maximum, required=True):
    item = value(data, key, required)
    if item is None:
        return None
    if (
        not isinstance(item, str)
        or len(item) > maximum
        or any(ord(c) < 32 and c not in "\n\r\t" for c in item)
    ):
        fail(f"{LABELS.get(key, key)} phải là văn bản tối đa {maximum} ký tự")
    return item


def full_name(data, key="HoTen"):
    name = " ".join(text(data, key, 100).split())
    if len(name.split()) < 2 or not all(c.isalpha() or c in " '-" for c in name):
        fail("Họ tên cần đầy đủ, chỉ gồm chữ và dấu cách")
    return name


def as_int(data, key):
    raw = value(data, key)
    if isinstance(raw, bool) or not re.fullmatch(r"[0-9]{1,10}", str(raw)):
        fail(f"{LABELS.get(key, key)} phải là số nguyên")
    number = int(raw)
    if number > 2147483647:
        fail(f"{LABELS.get(key, key)} vượt giới hạn cho phép")
    return number


def score(data, key, required=True, maximum=4):
    raw = value(data, key, required)
    if raw is None:
        return None
    try:
        number = Decimal(str(raw))
        if (
            not number.is_finite()
            or not 0 <= number <= maximum
            or number != number.quantize(Decimal("0.01"))
        ):
            raise ValueError
    except (InvalidOperation, ValueError, TypeError):
        fail(f"{LABELS.get(key, key)} phải từ 0 đến {maximum}, tối đa 2 số thập phân")
    return float(number)


def as_date(data, key, required=True, future=True):
    raw = value(data, key, required)
    if raw is None:
        return None
    if not isinstance(raw, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", raw):
        fail(f"{LABELS.get(key, key)} phải theo dạng YYYY-MM-DD")
    try:
        day = date.fromisoformat(raw)
    except (ValueError, TypeError):
        fail(f"{LABELS.get(key, key)} không hợp lệ")
    if not future and day > date.today():
        fail(f"{LABELS.get(key, key)} không được sau hôm nay")
    return day


def school_year(raw):
    if (
        not isinstance(raw, str)
        or not re.fullmatch(r"20\d{2}-20\d{2}", raw)
        or int(raw[5:]) != int(raw[:4]) + 1
    ):
        fail("Năm học phải theo dạng 2026-2027 và gồm hai năm liên tiếp")
    return raw


def completed_period(current=None):
    current = current or current_academic_period()
    start = int(current["NamHoc"][:4]) - (current["HocKy"] == 1)
    return dict(NamHoc=f"{start}-{start + 1}", HocKy=2 if current["HocKy"] == 1 else 1)


def academic_grade(number):
    for minimum, label in (
        (3.6, "Xuất sắc"),
        (3.2, "Giỏi"),
        (2.5, "Khá"),
        (2, "Trung bình"),
        (0, "Yếu"),
    ):
        if number >= minimum:
            return label


def student_code(raw):
    if (
        not isinstance(raw, str)
        or not re.fullmatch(r"202\d{6}", raw)
        or int(raw[:4]) > date.today().year
    ):
        fail(
            "Mã học viên gồm 9 chữ số bắt đầu bằng 202, năm nhập học không ở tương lai"
        )
    return raw


def student_details(data, current=None):
    data = {**(current or {}), **data}
    name = full_name(data)
    school_class = text(data, "Lop", 40)
    course = text(data, "KhoaHoc", 20)
    if course not in ("K58", "K59", "K60", "K61"):
        fail("Khóa học phải là K58, K59, K60 hoặc K61")
    if data.get("MaHV") and 1964 + int(course[1:]) != int(data["MaHV"][:4]):
        fail("Khóa học không khớp năm nhập học trong mã học viên")
    birthday = as_date(data, "NgaySinh", future=False)
    if birthday < date(1900, 1, 1):
        fail("Ngày sinh phải từ năm 1900")
    if data.get("MaHV") and birthday.year >= int(data["MaHV"][:4]):
        fail("Ngày sinh phải trước năm nhập học")
    email = text(data, "Email", 150, False)
    if email and not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        fail("Email không hợp lệ")
    return name, school_class, course, birthday, email


def checked_unit(unit, course):
    if unit == "Hệ 3":
        return unit
    match = re.fullmatch(r"Đại đội ([1-4])(\d{2}), Tiểu đoàn \1", unit)
    if not match or "K" + match[2] != course:
        fail("Đơn vị phải đúng tiểu đoàn và khóa học, hoặc Hệ 3")
    return unit


def checked_class(cursor, unit, course, school_class):
    name = cursor.execute(
        "SELECT Lop FROM DANHMUCLOP WHERE DonVi=? AND KhoaHoc=? AND Lop=?",
        unit,
        course,
        school_class,
    ).fetchval()
    if not name:
        fail("Lớp không thuộc danh mục của đơn vị và khóa đã chọn")
    return name


def checked_result(data, latest=None):
    year = school_year(text(data, "NamHoc", 9))
    semester = as_int(data, "HocKy")
    if semester not in (1, 2):
        fail("Học kỳ phải là 1 hoặc 2")
    latest = latest or completed_period()
    if (year, semester) > (latest["NamHoc"], latest["HocKy"]):
        fail(
            f"Học kỳ chưa kết thúc. Chỉ nhập đến HK{latest['HocKy']} năm {latest['NamHoc']}"
        )
    point = score(data, "DiemTB")
    academic = academic_grade(point)
    supplied = text(data, "XepLoaiHT", 30, False)
    if supplied and supplied != academic:
        fail("Xếp loại học tập không khớp điểm hệ 4")
    training = text(data, "XepLoaiRL", 30)
    if training not in REVIEW_RANK:
        fail("Xếp loại rèn luyện không hợp lệ")
    result = dict(
        NamHoc=year,
        HocKy=semester,
        DiemTB=point,
        XepLoaiHT=academic,
        XepLoaiRL=training,
    )
    if "DiemChiHuy" in data:
        result["DiemChiHuy"] = score(data, "DiemChiHuy", False, maximum=10)
    if "KyLuatDen" in data:
        result["KyLuatDen"] = as_date(data, "KyLuatDen", False)
    if "HinhThucKyLuat" in data:
        result["HinhThucKyLuat"] = text(data, "HinhThucKyLuat", 300, False)
    return result


USER_ROLES = ("canbo", "chiuy", "tochuc", "hocvien", "quantri", "kiemtra")


def account_details(data, creating=False):
    name = full_name(data)
    group = text(data, "MaNhom", 30)
    if group not in USER_ROLES:
        fail("Vai trò không hợp lệ")
    unit = text(data, "PhamViDonVi", 40) if group in ("canbo", "chiuy") else None
    student = student_code(text(data, "MaHV", 9)) if group == "hocvien" else None
    expires = as_date(data, "HetHanTaiKhoan") if group == "kiemtra" else None
    if expires and expires < date.today():
        fail("Ngày hết hạn tài khoản không được trước hôm nay")
    password = data.get("MatKhau")
    if password in (None, "") and not creating:
        password = None
    elif (
        not isinstance(password, str)
        or not 12 <= len(password) <= 200
        or not password.strip()
    ):
        fail("Mật khẩu cần từ 12 đến 200 ký tự")
    return name, group, unit, student, expires, password
