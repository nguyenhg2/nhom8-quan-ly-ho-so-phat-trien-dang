from ..services.validation import academic_grade


def unit(group, cohort):
    return f"Đại đội {group}{cohort}, Tiểu đoàn {group}" if group else "Hệ 3"


def demo_rows():
    students = []
    for i, (name, born, group, cohort, school_class) in enumerate(PROFILES, 1):
        code = f"{1964+cohort}01{200+i:03d}"
        students.append(
            (
                code,
                name,
                born,
                unit(group, cohort),
                school_class,
                f"K{cohort}",
                f"hv{code}@example.test",
            )
        )
    family = [
        "Nguyễn",
        "Trần",
        "Lê",
        "Phạm",
        "Hoàng",
        "Vũ",
        "Đỗ",
        "Bùi",
        "Ngô",
        "Đặng",
        "Phan",
        "Võ",
        "Đinh",
        "Dương",
        "Hồ",
        "Hà",
        "Đoàn",
        "Tạ",
        "Lý",
        "Trịnh",
    ]
    middle = [
        "Minh",
        "Quốc",
        "Hoàng",
        "Đức",
        "Gia",
        "Tuấn",
        "Thanh",
        "Nhật",
        "Hải",
        "Anh",
    ]
    given = [
        "An",
        "Bảo",
        "Bình",
        "Cường",
        "Dũng",
        "Đạt",
        "Hải",
        "Hiếu",
        "Huy",
        "Khánh",
        "Kiên",
        "Long",
        "Mạnh",
        "Nam",
        "Phong",
        "Phúc",
        "Quân",
        "Sơn",
        "Thắng",
        "Việt",
        "Anh",
        "Châu",
        "Duy",
        "Hùng",
        "Khang",
        "Lâm",
        "Minh",
        "Nguyên",
        "Phước",
        "Tân",
        "Thành",
        "Thiện",
        "Thuận",
        "Trí",
        "Trung",
        "Tuấn",
        "Vinh",
        "Vũ",
        "Bách",
        "Đông",
    ]
    classes = {
        1: ["CNTT1", "CNTT2", "CNTT3"],
        2: ["Đạn 1", "Đạn 2", "Cơ khí vũ khí"],
        3: ["Thông tin 1", "Thông tin 2", "Điện tử"],
        4: ["Xe máy công binh 1", "Xe máy công binh 2", "Cơ khí động lực"],
        0: ["DKNN"],
    }
    for cohort in range(58, 62):
        needed = 200 - sum(x[5] == f"K{cohort}" for x in students)
        for index in range(needed):
            group = [1, 2, 3, 4, 0][index % 5]
            code = f"{1964+cohort}02{index+1:03d}"
            name = f"{family[index%20]} {middle[(index//20+cohort)%10]} {given[(index//10+cohort*3)%40]}"
            born = f"{1946+cohort-index%2}-{index%12+1:02d}-{index%27+1:02d}"
            school_class = classes[group][(index // 5) % len(classes[group])]
            students.append(
                (
                    code,
                    name,
                    born,
                    unit(group, cohort),
                    school_class,
                    f"K{cohort}",
                    f"hv{code}@example.test",
                )
            )
    results = []
    active = []
    recent = [("2026-2027", 1), ("2025-2026", 2), ("2025-2026", 1)]
    original_scores = [
        3.28,
        3.04,
        2.72,
        3.48,
        2.84,
        3.6,
        3.36,
        3.12,
        2.64,
        2.9,
        2.96,
        3.52,
        3.16,
        2.76,
        3.44,
        3.68,
        2.92,
        3.24,
    ]
    for index, student in enumerate(students):
        code = student[0]
        case = (index // 5) % 10
        if index < len(PROFILES):
            case = 0
        if code == "202501205":
            case = 7
        if code == "202301210":
            case = 8
        if case == 7:
            active.append(code)
        for year in range(int(code[:4]), 2027):
            for semester in (1, 2):
                if year == 2026 and semester == 2:
                    continue
                period = (f"{year}-{year+1}", semester)
                if case == 4 and period == recent[1]:
                    continue
                point = (
                    original_scores[index]
                    if index < len(PROFILES)
                    else round(2.75 + ((index * 17 + year + semester) % 100) / 100, 2)
                )
                command = round(6.75 + (index % 10) / 4, 2)
                training = "Xuất sắc" if index % 7 == 0 else "Tốt"
                if case == 3 and period == recent[1]:
                    point = 2.2
                if case == 5 and period == recent[2]:
                    training = "Trung bình"
                if case == 6 and period == recent[1]:
                    command = 5.0
                if case == 8:
                    if period == recent[0]:
                        point = 2.9
                    if period == recent[1]:
                        point = 3.6
                point = min(4, point)
                results.append(
                    (
                        code,
                        period[0],
                        semester,
                        point,
                        academic_grade(point),
                        training,
                        command,
                        "Giấy khen học tập" if point >= 3.8 else None,
                        None,
                    )
                )
    return students, results, active


PROFILES = [
    ("Nguyễn Minh Quân", "2004-02-18", 1, 59, "CNTT3"),
    ("Trần Quốc Bảo", "2004-07-09", 2, 58, "Đạn 1"),
    ("Lê Hoàng Nam", "2005-01-23", 3, 60, "Thông tin"),
    ("Phạm Đức Anh", "2005-11-04", 1, 60, "CNTT3"),
    ("Hoàng Gia Huy", "2006-05-16", 2, 61, "Đạn 1"),
    ("Vũ Tuấn Kiệt", "2006-09-27", 3, 61, "Thông tin"),
    ("Đỗ Thanh Bình", "2005-03-12", 1, 59, "CNTT3"),
    ("Bùi Nhật Minh", "2003-06-30", 2, 58, "Đạn 1"),
    ("Ngô Văn Khánh", "2004-06-07", 4, 58, "Xe máy công binh"),
    ("Đặng Hải Long", "2004-08-21", 1, 59, "CNTT3"),
    ("Phan Anh Tuấn", "2005-10-02", 2, 60, "Đạn 1"),
    ("Võ Đức Thịnh", "2005-04-14", 4, 60, "Xe máy công binh"),
    ("Nguyễn Thị Ngọc Anh", "2005-02-26", 1, 59, "CNTT3"),
    ("Trần Thị Thu Hà", "2006-05-19", 2, 61, "Đạn 1"),
    ("Lê Thị Minh Châu", "2006-09-11", 0, 61, "DKNN"),
    ("Phạm Thị Bảo Ngọc", "2004-10-25", 1, 59, "CNTT3"),
    ("Hoàng Thị Thanh Huyền", "2003-12-03", 2, 58, "Đạn 1"),
    ("Vũ Thị Mai Anh", "2005-01-17", 0, 60, "DKNN"),
]
