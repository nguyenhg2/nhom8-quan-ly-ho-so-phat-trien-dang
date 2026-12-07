-- Reuse correction requests to track signed requests for missing information.
IF COL_LENGTH('YEUCAUDIEUCHINH', 'LoaiYeuCau') IS NULL
BEGIN
 ALTER TABLE YEUCAUDIEUCHINH ADD
  LoaiYeuCau NVARCHAR(20) NOT NULL DEFAULT N'Điều chỉnh',
  NguonYeuCau NVARCHAR(20) NULL,
  HanTraLoi DATE NULL,
  CanhBaoId INT NULL REFERENCES CANHBAO(Id),
  SoVanBan NVARCHAR(80) NULL,
  BangKetQua NVARCHAR(30) NULL,
  KhoaKetQua INT NULL;
END;
GO
UPDATE r SET NguonYeuCau=CASE WHEN u.MaNhom=N'hocvien' THEN N'Học viên' ELSE N'Cán bộ' END
FROM YEUCAUDIEUCHINH r JOIN NGUOIDUNG u ON u.Id=r.NguoiYeuCau
WHERE r.NguonYeuCau IS NULL;
GO
ALTER TABLE YEUCAUDIEUCHINH ALTER COLUMN NguonYeuCau NVARCHAR(20) NOT NULL;
GO
ALTER TABLE YEUCAUDIEUCHINH DROP CONSTRAINT CK_DIEUCHINH_DUYET;
ALTER TABLE YEUCAUDIEUCHINH ADD CONSTRAINT CK_DIEUCHINH_DUYET CHECK (
 (LoaiYeuCau=N'Điều chỉnh' AND
  (KhoaBanGhi IS NULL OR
   (TruongDuLieu IS NOT NULL AND NoiDungDeNghi IS NOT NULL AND
    ((TrangThai=N'Chờ duyệt' AND NguoiDuyet IS NULL) OR
     (TrangThai IN (N'Chấp thuận',N'Từ chối') AND NguoiDuyet IS NOT NULL
      AND NguoiDuyet<>NguoiYeuCau AND NULLIF(LTRIM(RTRIM(LyDoXuLy)),N'') IS NOT NULL)))))
 OR
 (LoaiYeuCau=N'Thu thập' AND KhoaBanGhi IS NOT NULL AND TruongDuLieu IS NOT NULL
  AND NoiDungDeNghi IS NOT NULL AND HanTraLoi IS NOT NULL AND SoVanBan IS NOT NULL
  AND ((TrangThai=N'Chờ trả lời' AND NguoiDuyet IS NULL AND KhoaKetQua IS NULL)
    OR (TrangThai=N'Đã nhận' AND NguoiDuyet IS NOT NULL AND BangKetQua IS NOT NULL
        AND KhoaKetQua IS NOT NULL AND NULLIF(LTRIM(RTRIM(LyDoXuLy)),N'') IS NOT NULL)))
);
