from __future__ import annotations


def field(name, label, kind="text", required=True, options=None, **limits):
    value = {"name": name, "label": label, "type": kind, "required": required, **limits}
    if options:
        value["options"] = options
    return value


STEPS = [
    {
        "code": "1.1",
        "title": "Cập nhật kết quả học tập, rèn luyện",
        "role": "canbo",
        "fields": [
            field("MaHV", "Mã học viên"),
            field("NamHoc", "Năm học", pattern=r"20\d{2}-20\d{2}", maxlength=9),
            field("HocKy", "Học kỳ", "select", options=["1", "2"]),
            field(
                "DiemTB",
                "Kết quả học tập (thang 4)",
                "number",
                min=0,
                max=4,
                step="0.01",
            ),
            field(
                "XepLoaiRL",
                "Xếp loại rèn luyện",
                "select",
                options=["Xuất sắc", "Tốt", "Khá", "Trung bình", "Yếu"],
            ),
            field(
                "DiemChiHuy",
                "Đánh giá 508 (thang 10)",
                "number",
                False,
                min=0,
                max=10,
                step="0.01",
            ),
            field(
                "HinhThucKyLuat", "Hình thức kỷ luật", "textarea", False, maxlength=300
            ),
            field("KyLuatDen", "Kỷ luật đến ngày", "date", False),
        ],
    },
    {
        "code": "1.2",
        "title": "Lập danh sách nguồn",
        "role": "canbo",
        "fields": [
            field("TenDot", "Tên đợt xét", maxlength=100),
            field("NamHoc", "Năm học", pattern=r"20\d{2}-20\d{2}", maxlength=9),
            field("HocKyXet", "Học kỳ xét", "select", options=["1", "2"]),
            field("DonVi", "Đơn vị"),
            field("NgayLap", "Ngày lập", "date"),
            field("MaHVList", "Mã học viên đề xuất, phân cách dấu phẩy", "textarea"),
        ],
    },
    {
        "code": "1.3",
        "title": "Xét danh sách nguồn",
        "role": "chiuy",
        "fields": [
            field("DsNguonId", "Mã danh sách", "number"),
            field(
                "KetQua",
                "Kết quả",
                "select",
                options=["Thông qua", "Yêu cầu điều chỉnh"],
            ),
            field("YKien", "Ý kiến", "textarea", False),
        ],
    },
    {
        "code": "1.4",
        "title": "Ghi nhận giấy chứng nhận bồi dưỡng",
        "role": "canbo",
        "fields": [
            field("MaHV", "Mã học viên"),
            field("SoGiay", "Số giấy", maxlength=80),
            field("NgayCap", "Ngày cấp", "date"),
        ],
    },
]
STEP_BY_CODE = {step["code"]: step for step in STEPS}
