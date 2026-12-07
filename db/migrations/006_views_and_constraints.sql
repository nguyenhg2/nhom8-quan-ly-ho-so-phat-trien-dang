-- Fields present in the report's family biodata but missing from the first schema.
IF COL_LENGTH('LYLICH', 'DanToc') IS NULL
 ALTER TABLE LYLICH ADD DanToc NVARCHAR(50) NULL, HoanCanhKinhTe VARBINARY(MAX) NULL;
IF COL_LENGTH('CT_LYLICH', 'DanToc') IS NULL
 ALTER TABLE CT_LYLICH ADD DanToc NVARCHAR(50) NULL, HoanCanhKinhTe VARBINARY(MAX) NULL;

-- Keep the most important rules close to the data. Old correction rows have no
-- KhoaBanGhi, so the new rule applies to requests created by the new API.
IF NOT EXISTS (SELECT 1 FROM sys.check_constraints WHERE name=N'CK_TIEUCHI_CHIHUY')
 ALTER TABLE TIEUCHIXET ADD CONSTRAINT CK_TIEUCHI_CHIHUY
 CHECK (DiemChiHuyToiThieu BETWEEN 0 AND 10);
IF NOT EXISTS (SELECT 1 FROM sys.check_constraints WHERE name=N'CK_DIEUCHINH_DUYET')
 ALTER TABLE YEUCAUDIEUCHINH ADD CONSTRAINT CK_DIEUCHINH_DUYET CHECK (
  KhoaBanGhi IS NULL OR
  (TruongDuLieu IS NOT NULL AND NoiDungDeNghi IS NOT NULL AND
   ((TrangThai=N'Chờ duyệt' AND NguoiDuyet IS NULL) OR
    (TrangThai IN (N'Chấp thuận',N'Từ chối') AND NguoiDuyet IS NOT NULL
     AND NguoiDuyet<>NguoiYeuCau AND NULLIF(LTRIM(RTRIM(LyDoXuLy)),N'') IS NOT NULL)))
 );

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name=N'IX_CT_DSNGUON_MAHV' AND object_id=OBJECT_ID(N'dbo.CT_DSNGUON'))
 CREATE INDEX IX_CT_DSNGUON_MAHV ON CT_DSNGUON(MaHV,DsNguonId);
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name=N'IX_CT_KEHOACH_MAHV' AND object_id=OBJECT_ID(N'dbo.CT_KEHOACHPTD'))
 CREATE INDEX IX_CT_KEHOACH_MAHV ON CT_KEHOACHPTD(MaHV,KeHoachId);
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name=N'IX_DIEUCHINH_MAHV' AND object_id=OBJECT_ID(N'dbo.YEUCAUDIEUCHINH'))
 CREATE INDEX IX_DIEUCHINH_MAHV ON YEUCAUDIEUCHINH(MaHV,TrangThai,Id);
GO

-- Status is derived from approved records, not stored and synchronized by hand.
CREATE OR ALTER VIEW V_TIENTRINH_HOSO AS
SELECT h.MaHV,h.HoTen,h.DonVi,h.Lop,CASE
 WHEN EXISTS(SELECT 1 FROM QUYETDINH q WHERE q.MaHV=h.MaHV AND q.Loai=N'Chính thức') THEN N'Đảng viên chính thức'
 WHEN EXISTS(SELECT 1 FROM BANTUKD b WHERE b.MaHV=h.MaHV)
  AND EXISTS(SELECT 1 FROM BANNHANXET b WHERE b.MaHV=h.MaHV)
  AND EXISTS(SELECT 1 FROM TONGHOPYKIENDB t WHERE t.MaHV=h.MaHV) THEN N'Đang xét chính thức'
 WHEN EXISTS(SELECT 1 FROM LEKETNAP l WHERE l.MaHV=h.MaHV) THEN N'Đảng viên dự bị'
 WHEN EXISTS(SELECT 1 FROM NQDANGUYKN n WHERE n.MaHV=h.MaHV AND n.TrangThaiDuyet=3) THEN N'Đảng ủy đề nghị kết nạp'
 WHEN EXISTS(SELECT 1 FROM NQKETNAP n WHERE n.MaHV=h.MaHV AND n.TrangThaiDuyet=3) THEN N'Chi bộ đề nghị kết nạp'
 WHEN EXISTS(SELECT 1 FROM LYLICH l WHERE l.MaHV=h.MaHV AND l.NgayThamTra IS NOT NULL) THEN N'Hoàn tất thẩm tra'
 WHEN EXISTS(SELECT 1 FROM PHIEUXACMINH p WHERE p.MaHV=h.MaHV) THEN N'Đang thẩm tra'
 WHEN EXISTS(SELECT 1 FROM DONXIN d WHERE d.MaHV=h.MaHV)
  AND EXISTS(SELECT 1 FROM LYLICH l WHERE l.MaHV=h.MaHV)
  AND EXISTS(SELECT 1 FROM NQGIOITHIEUDOAN n WHERE n.MaHV=h.MaHV)
  AND EXISTS(SELECT 1 FROM GIAYGT g WHERE g.MaHV=h.MaHV) THEN N'Đã nộp hồ sơ'
 WHEN EXISTS(SELECT 1 FROM GIAYCNBD g WHERE g.MaHV=h.MaHV) THEN N'Đã bồi dưỡng'
 WHEN EXISTS(SELECT 1 FROM CT_DSNGUON c JOIN DSNGUON d ON d.Id=c.DsNguonId
  WHERE c.MaHV=h.MaHV AND d.TrangThaiDuyet=3) THEN N'Trong nguồn'
 ELSE N'Chưa vào nguồn' END AS TienTrinh
FROM HOCVIEN h;
GO

-- Plan comparison is shared by the API and future SQL reports.
CREATE OR ALTER VIEW V_LECH_KEHOACH AS
SELECT m.Id,m.MaHV,h.HoTen,h.DonVi,m.CongDoan,m.MocKeHoach,
 actual.NgayThucTe, difference.DoLech,
 CASE WHEN difference.DoLech<=0 THEN 0 WHEN difference.DoLech<=15 THEN 1
  WHEN difference.DoLech<=30 THEN 2 ELSE 3 END AS MucDo,
 CASE WHEN actual.NgayThucTe IS NULL THEN N'Chưa thực hiện' ELSE N'Đã thực hiện' END AS TrangThai
FROM CT_KEHOACHPTD m
JOIN KEHOACHPTD p ON p.Id=m.KeHoachId AND p.TrangThaiDuyet=3
JOIN HOCVIEN h ON h.MaHV=m.MaHV
OUTER APPLY (SELECT TOP 1 NgayCap FROM GIAYCNBD WHERE MaHV=m.MaHV ORDER BY NgayCap DESC) b
LEFT JOIN DONXIN d ON d.MaHV=m.MaHV
LEFT JOIN LYLICH l ON l.MaHV=m.MaHV
LEFT JOIN NQKETNAP n ON n.MaHV=m.MaHV
LEFT JOIN QUYETDINH qk ON qk.MaHV=m.MaHV AND qk.Loai=N'Kết nạp'
LEFT JOIN QUYETDINH qc ON qc.MaHV=m.MaHV AND qc.Loai=N'Chính thức'
CROSS APPLY (SELECT CASE m.CongDoan
 WHEN N'Bồi dưỡng' THEN b.NgayCap WHEN N'Nộp đơn' THEN d.NgayNop
 WHEN N'Thẩm tra' THEN l.NgayThamTra WHEN N'Xét kết nạp' THEN n.NgayHop
 WHEN N'Quyết định' THEN qk.NgayQD WHEN N'Công nhận' THEN qc.NgayQD END AS NgayThucTe) actual
CROSS APPLY (SELECT DATEDIFF(DAY,m.MocKeHoach,COALESCE(actual.NgayThucTe,CONVERT(DATE,GETDATE()))) AS DoLech) difference;
GO
