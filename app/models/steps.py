"""Form fields, roles, and names for the 23 report steps."""

from __future__ import annotations


def field(name, label, kind="text", required=True, options=None):
    value = {"name": name, "label": label, "type": kind, "required": required}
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
            field("NamHoc", "Năm học"),
            field("HocKy", "Học kỳ", "select", options=["1", "2"]),
            field("DiemTB", "Điểm trung bình", "number"),
            field("XepLoaiHT", "Xếp loại học tập"),
            field(
                "XepLoaiRL",
                "Xếp loại rèn luyện",
                "select",
                options=["Xuất sắc", "Tốt", "Khá", "Trung bình", "Yếu"],
            ),
            field("DiemChiHuy", "Điểm năng lực chỉ huy", "number", False),
            field("HinhThucKyLuat", "Hình thức kỷ luật", "textarea", False),
            field("KyLuatDen", "Kỷ luật đến ngày", "date", False),
        ],
    },
    {
        "code": "1.2",
        "title": "Lập danh sách nguồn",
        "role": "canbo",
        "fields": [
            field("TenDot", "Tên đợt xét"),
            field("NamHoc", "Năm học"),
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
            field("SoGiay", "Số giấy"),
            field("NgayCap", "Ngày cấp", "date"),
            field("TepDinhKem", "Bản quét", "file", False),
        ],
    },
    {
        "code": "1.5",
        "title": "Tiếp nhận đơn xin vào Đảng",
        "role": "chiuy",
        "fields": [
            field("MaHV", "Mã học viên"),
            field("NgayNop", "Ngày nộp", "date"),
            field("NoiDung", "Nội dung đơn", "textarea"),
            field("TepDinhKem", "Bản quét đơn", "file", False),
        ],
    },
    {
        "code": "1.6",
        "title": "Tiếp nhận lý lịch",
        "role": "chiuy",
        "fields": [
            field("MaHV", "Mã học viên"),
            field("NgayNop", "Ngày nộp", "date"),
            field("QueQuan", "Quê quán"),
            field("DanToc", "Dân tộc", "text", False),
            field("TonGiao", "Tôn giáo", "text", False),
            field("NoiO", "Nơi ở", "text", False),
            field("HoanCanhKinhTe", "Hoàn cảnh kinh tế", "textarea", False),
            field("LichSuBanThan", "Lịch sử bản thân", "textarea", False),
            field("ThanNhan", "Thân nhân (JSON)", "json", False),
        ],
    },
    {
        "code": "1.7",
        "title": "Tiếp nhận nghị quyết giới thiệu của Đoàn",
        "role": "chiuy",
        "fields": [
            field("MaHV", "Mã học viên"),
            field("SoNQ", "Số nghị quyết"),
            field("NgayNQ", "Ngày nghị quyết", "date"),
            field("TepDinhKem", "Bản quét", "file"),
        ],
    },
    {
        "code": "1.8",
        "title": "Ghi nhận giấy giới thiệu của đảng viên",
        "role": "chiuy",
        "fields": [
            field("MaHV", "Mã học viên"),
            field("MaDV", "Mã đảng viên giới thiệu"),
            field("NgayGT", "Ngày giới thiệu", "date"),
            field("TepDinhKem", "Bản quét", "file"),
        ],
    },
    {
        "code": "2.1",
        "title": "Lập phiếu thẩm tra xác minh bổ sung",
        "role": "tochuc",
        "fields": [
            field("MaHV", "Mã học viên"),
            field("SoPhieu", "Số phiếu"),
            field("NgayLap", "Ngày lập", "date"),
            field("KetQua", "Kết quả xác minh", "textarea"),
            field(
                "ChiTietXacMinh",
                "Nội dung xác minh từng thân nhân (JSON)",
                "json",
                False,
            ),
            field("TepDinhKem", "Bản quét", "file", False),
        ],
    },
    {
        "code": "2.2",
        "title": "Kết luận thẩm tra lý lịch",
        "role": "tochuc",
        "fields": [
            field("MaHV", "Mã học viên"),
            field("KetLuan", "Kết luận", "textarea"),
            field("NgayThamTra", "Ngày kết luận", "date"),
        ],
    },
    {
        "code": "2.3",
        "title": "Tổng hợp ý kiến người xin vào Đảng",
        "role": "chiuy",
        "fields": [
            field("MaHV", "Mã học viên"),
            field("NgayLap", "Ngày tổng hợp", "date"),
            field("YKienDoan", "Ý kiến Đoàn", "textarea"),
            field("YKienCuTru", "Ý kiến nơi cư trú", "textarea"),
            field("KetLuan", "Kết luận", "textarea", False),
        ],
    },
    {
        "code": "2.4",
        "title": "Nghị quyết chi bộ đề nghị kết nạp",
        "role": "chiuy",
        "fields": [
            field("MaHV", "Mã học viên"),
            field("SoNQ", "Số nghị quyết"),
            field("NgayHop", "Ngày họp", "date"),
            field("TongSo", "Tổng đảng viên chính thức", "number"),
            field("CoMat", "Số có mặt", "number"),
            field("TanThanh", "Số tán thành", "number"),
            field("TepDinhKem", "Bản quét nghị quyết", "file"),
        ],
    },
    {
        "code": "2.5",
        "title": "Thẩm định hồ sơ đề nghị kết nạp",
        "role": "tochuc",
        "fields": [
            field("MaHV", "Mã học viên"),
            field("NgayThamDinh", "Ngày thẩm định", "date"),
            field("KetQua", "Kết quả", "select", options=["Đạt", "Bổ sung"]),
            field("GhiChu", "Ghi chú", "textarea", False),
        ],
    },
    {
        "code": "2.6",
        "title": "Nghị quyết đảng ủy đề nghị kết nạp",
        "role": "tochuc",
        "fields": [
            field("MaHV", "Mã học viên"),
            field("SoNQ", "Số nghị quyết"),
            field("NgayHop", "Ngày họp", "date"),
            field("TongSo", "Tổng cấp ủy viên", "number"),
            field("CoMat", "Số có mặt", "number"),
            field("TanThanh", "Số tán thành", "number"),
            field("TepDinhKem", "Bản quét nghị quyết", "file"),
        ],
    },
    {
        "code": "2.7",
        "title": "Ghi nhận quyết định kết nạp",
        "role": "tochuc",
        "fields": [
            field("MaHV", "Mã học viên"),
            field("SoQD", "Số quyết định"),
            field("NgayQD", "Ngày quyết định", "date"),
            field("TepDinhKem", "Bản quét quyết định", "file"),
        ],
    },
    {
        "code": "2.8",
        "title": "Ghi nhận lễ kết nạp",
        "role": "chiuy",
        "fields": [
            field("MaHV", "Mã học viên"),
            field("NgayLe", "Ngày lễ", "date"),
            field("MaDVGiupDo", "Mã đảng viên giúp đỡ"),
        ],
    },
    {
        "code": "3.1",
        "title": "Tiếp nhận bản tự kiểm điểm",
        "role": "chiuy",
        "fields": [
            field("MaHV", "Mã học viên"),
            field("NgayNop", "Ngày nộp", "date"),
            field("NoiDung", "Nội dung", "textarea"),
            field("TepDinhKem", "Bản quét", "file", False),
        ],
    },
    {
        "code": "3.2",
        "title": "Bản nhận xét đảng viên dự bị",
        "role": "chiuy",
        "fields": [
            field("MaHV", "Mã học viên"),
            field("MaDV", "Đảng viên giúp đỡ"),
            field("NgayLap", "Ngày lập", "date"),
            field("UuDiem", "Ưu điểm", "textarea"),
            field("KhuyetDiem", "Khuyết điểm", "textarea"),
            field("DeNghi", "Đề nghị", "textarea"),
        ],
    },
    {
        "code": "3.3",
        "title": "Tổng hợp ý kiến đảng viên dự bị",
        "role": "chiuy",
        "fields": [
            field("MaHV", "Mã học viên"),
            field("NgayLap", "Ngày tổng hợp", "date"),
            field("YKienDoan", "Ý kiến Đoàn", "textarea"),
            field("YKienCuTru", "Ý kiến nơi cư trú", "textarea"),
        ],
    },
    {
        "code": "3.4",
        "title": "Nghị quyết chi bộ đề nghị chính thức",
        "role": "chiuy",
        "fields": [
            field("MaHV", "Mã học viên"),
            field("SoNQ", "Số nghị quyết"),
            field("NgayHop", "Ngày họp", "date"),
            field("TongSo", "Tổng đảng viên chính thức", "number"),
            field("CoMat", "Số có mặt", "number"),
            field("TanThanh", "Số tán thành", "number"),
            field("TepDinhKem", "Bản quét nghị quyết", "file"),
        ],
    },
    {
        "code": "3.5",
        "title": "Nghị quyết đảng ủy đề nghị chính thức",
        "role": "tochuc",
        "fields": [
            field("MaHV", "Mã học viên"),
            field("SoNQ", "Số nghị quyết"),
            field("NgayHop", "Ngày họp", "date"),
            field("TongSo", "Tổng cấp ủy viên", "number"),
            field("CoMat", "Số có mặt", "number"),
            field("TanThanh", "Số tán thành", "number"),
            field("TepDinhKem", "Bản quét nghị quyết", "file"),
        ],
    },
    {
        "code": "3.6",
        "title": "Ghi nhận quyết định công nhận chính thức",
        "role": "tochuc",
        "fields": [
            field("MaHV", "Mã học viên"),
            field("SoQD", "Số quyết định"),
            field("NgayQD", "Ngày quyết định", "date"),
            field("TepDinhKem", "Bản quét quyết định", "file"),
        ],
    },
    {
        "code": "3.7",
        "title": "Lập báo cáo phát triển Đảng",
        "role": "tochuc",
        "fields": [
            field("TuNgay", "Từ ngày", "date"),
            field("DenNgay", "Đến ngày", "date"),
            field("DonVi", "Đơn vị", "text", False),
        ],
    },
]
STEP_BY_CODE = {step["code"]: step for step in STEPS}
