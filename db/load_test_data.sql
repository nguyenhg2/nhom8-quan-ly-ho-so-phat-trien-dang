-- Optional synthetic load-test dataset. Run only after install_demo.sql on a fresh demo database.
-- sqlcmd -S . -E -b -f 65001 -v DatabaseName=HTTT_PTD_LoadTest -i db\load_test_data.sql
USE [$(DatabaseName)];
GO
SET NOCOUNT ON;
SET XACT_ABORT ON;
IF (SELECT COUNT(*) FROM HOCVIEN)<>18
 OR (SELECT COUNT(*) FROM DANGVIEN)<>6
 OR (SELECT COUNT(*) FROM KETQUAHTRL)<>18
 THROW 51021, N'Chỉ chạy tệp này một lần trên CSDL demo mới cài.', 1;

BEGIN TRAN;
WITH n AS (
 SELECT 1 AS i UNION ALL SELECT i+1 FROM n WHERE i<2982
)
INSERT HOCVIEN(MaHV,HoTen,NgaySinh,DonVi,Lop,KhoaHoc,Email)
SELECT CONVERT(NVARCHAR(4),1964+v.Khoa)+RIGHT(N'00000'+CONVERT(NVARCHAR(5),i+5000),5),
 CHOOSE((i-1)%12+1,N'Nguyễn',N'Trần',N'Lê',N'Phạm',N'Hoàng',N'Vũ',N'Đỗ',N'Bùi',N'Ngô',N'Đặng',N'Phan',N'Võ')+N' '+
 CHOOSE(((i-1)/12)%12+1,N'Văn',N'Đức',N'Quang',N'Minh',N'Quốc',N'Thành',N'Hữu',N'Trọng',N'Tuấn',N'Anh',N'Gia',N'Thanh')+N' '+
 CHOOSE(((i-1)/144)%21+1,N'An',N'Bảo',N'Bình',N'Cường',N'Dũng',N'Đạt',N'Hải',N'Hiếu',N'Hoàng',N'Huy',N'Khánh',N'Kiên',N'Long',N'Mạnh',N'Nam',N'Phong',N'Phúc',N'Quân',N'Sơn',N'Thắng',N'Việt'),
 DATEFROMPARTS(v.Khoa+1945,1+(i*7)%12,1+(i*11)%28),
 CASE WHEN v.Nhom=5 THEN N'Hệ 3' ELSE N'Đại đội '+CONVERT(NVARCHAR(1),v.Nhom)+CONVERT(NVARCHAR(2),v.Khoa)+N', Tiểu đoàn '+CONVERT(NVARCHAR(1),v.Nhom) END,
 CHOOSE(v.Nhom,N'CNTT3',N'Đạn 1',N'Thông tin',N'Xe máy công binh',N'DKNN'),
 CASE WHEN v.Nhom=5 THEN N'DKNN '+CONVERT(NVARCHAR(4),1964+v.Khoa) ELSE N'K'+CONVERT(NVARCHAR(2),v.Khoa) END,
 N'hv'+CONVERT(NVARCHAR(4),1964+v.Khoa)+RIGHT(N'00000'+CONVERT(NVARCHAR(5),i+5000),5)+N'@example.test'
FROM n CROSS APPLY (VALUES(
 CASE WHEN (i-1)%5=4 THEN 59+(i-1)%3 ELSE 58+(i-1)%4 END,
 (i-1)%5+1
)) v(Khoa,Nhom)
OPTION (MAXRECURSION 0);

WITH n AS (
 SELECT 1 AS i UNION ALL SELECT i+1 FROM n WHERE i<394
)
INSERT DANGVIEN(MaDV,HoTen,DonVi,NgayChinhThuc,NgayBatDauCungHoc)
SELECT N'DVL'+RIGHT(N'0000'+CONVERT(NVARCHAR(4),i),4),
 CHOOSE((i-1)%12+1,N'Nguyễn',N'Trần',N'Lê',N'Phạm',N'Hoàng',N'Vũ',N'Đỗ',N'Bùi',N'Ngô',N'Đặng',N'Phan',N'Võ')+N' '+
 CHOOSE(((i-1)/12)%12+1,N'Văn',N'Đức',N'Quang',N'Minh',N'Quốc',N'Thành',N'Hữu',N'Trọng',N'Tuấn',N'Anh',N'Gia',N'Thanh')+N' '+
 CHOOSE(((i-1)/144)%21+1,N'An',N'Bảo',N'Bình',N'Cường',N'Dũng',N'Đạt',N'Hải',N'Hiếu',N'Hoàng',N'Huy',N'Khánh',N'Kiên',N'Long',N'Mạnh',N'Nam',N'Phong',N'Phúc',N'Quân',N'Sơn',N'Thắng',N'Việt'),
 CASE WHEN v.Nhom=5 THEN N'Hệ 3' ELSE N'Đại đội '+CONVERT(NVARCHAR(1),v.Nhom)+CONVERT(NVARCHAR(2),v.Khoa)+N', Tiểu đoàn '+CONVERT(NVARCHAR(1),v.Nhom) END,
 DATEFROMPARTS(2020+i%3,1+(i*3)%12,1+(i*7)%28),
 DATEFROMPARTS(2022+i%2,1+(i*5)%12,1+(i*9)%28)
FROM n CROSS APPLY (VALUES(
 CASE WHEN (i-1)%5=4 THEN 59+(i-1)%3 ELSE 58+(i-1)%4 END,
 (i-1)%5+1
)) v(Khoa,Nhom)
OPTION (MAXRECURSION 0);

INSERT KETQUAHTRL(MaHV,NamHoc,HocKy,DiemTB,XepLoaiHT,XepLoaiRL,DiemChiHuy)
SELECT h.MaHV,y.NamHoc,y.HocKy,v.Diem,
 CASE WHEN v.Diem>=9 THEN N'Xuất sắc' WHEN v.Diem>=8 THEN N'Giỏi' WHEN v.Diem>=7 THEN N'Khá' ELSE N'Trung bình' END,
 CASE WHEN v.Diem>=7 THEN N'Tốt' ELSE N'Khá' END,7.5
FROM HOCVIEN h
CROSS JOIN (VALUES
 (N'2024-2025',1),(N'2024-2025',2),
 (N'2025-2026',1),(N'2025-2026',2),
 (N'2026-2027',1),(N'2026-2027',2)
) y(NamHoc,HocKy)
CROSS APPLY (SELECT CAST(6.0+((CHECKSUM(h.MaHV,y.NamHoc,y.HocKy)&2147483647)%351)/100.0 AS DECIMAL(4,2)) AS Diem) v
WHERE NOT EXISTS (
 SELECT 1 FROM KETQUAHTRL k WHERE k.MaHV=h.MaHV AND k.NamHoc=y.NamHoc AND k.HocKy=y.HocKy
);
COMMIT;
SELECT (SELECT COUNT(*) FROM HOCVIEN) AS HocVien,
 (SELECT COUNT(*) FROM DANGVIEN) AS DangVien,
 (SELECT COUNT(*) FROM KETQUAHTRL) AS KetQuaHTRL;
GO
