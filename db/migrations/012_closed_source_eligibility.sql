-- Closed non-admission dossiers are no longer eligible for source selection.
CREATE OR ALTER VIEW V_TONGHOP_NGUON AS
WITH tieu_chi AS (
 SELECT NamHoc,DiemToiThieu,DiemChiHuyToiThieu,XepLoaiRLToiThieu,
  ROW_NUMBER() OVER(PARTITION BY NamHoc ORDER BY Id DESC) AS rn
 FROM TIEUCHIXET WHERE TrangThaiDuyet=3
), ket_qua AS (
 SELECT MaHV,NamHoc,DiemTB,DiemChiHuy,XepLoaiRL,KyLuatDen,
  ROW_NUMBER() OVER(PARTITION BY MaHV,NamHoc ORDER BY HocKy DESC,Id DESC) AS rn
 FROM KETQUAHTRL
), don_vi AS (
 SELECT DonVi FROM HOCVIEN UNION SELECT DonVi FROM KEHOACHPTD
), ke_hoach AS (
 SELECT DonVi,NamHoc,SUM(ChiTieuNguon) AS ChiTieuNguon
 FROM KEHOACHPTD WHERE TrangThaiDuyet=3 GROUP BY DonVi,NamHoc
), trong_nguon AS (
 SELECT h.DonVi,d.NamHoc,COUNT(DISTINCT c.MaHV) AS SoTrongNguon
 FROM DSNGUON d JOIN CT_DSNGUON c ON c.DsNguonId=d.Id
 JOIN HOCVIEN h ON h.MaHV=c.MaHV
 WHERE d.TrangThaiDuyet=3 GROUP BY h.DonVi,d.NamHoc
), tong_hop AS (
 SELECT u.DonVi,t.NamHoc,COUNT(h.MaHV) AS SoHocVien,
  COUNT(CASE WHEN closed.MaHV IS NULL AND k.DiemTB>=t.DiemToiThieu
   AND ISNULL(k.DiemChiHuy,0)>=t.DiemChiHuyToiThieu
   AND CASE k.XepLoaiRL WHEN N'Yếu' THEN 0 WHEN N'Trung bình' THEN 1
    WHEN N'Khá' THEN 2 WHEN N'Tốt' THEN 3 WHEN N'Xuất sắc' THEN 4 ELSE -1 END
    >= CASE t.XepLoaiRLToiThieu WHEN N'Yếu' THEN 0 WHEN N'Trung bình' THEN 1
    WHEN N'Khá' THEN 2 WHEN N'Tốt' THEN 3 WHEN N'Xuất sắc' THEN 4 ELSE 99 END
   AND (k.KyLuatDen IS NULL OR k.KyLuatDen<CONVERT(date,GETDATE()))
   THEN h.MaHV END) AS SoDuDieuKien
 FROM don_vi u CROSS JOIN tieu_chi t
 LEFT JOIN HOCVIEN h ON h.DonVi=u.DonVi
 LEFT JOIN ket_qua k ON k.MaHV=h.MaHV AND k.NamHoc=t.NamHoc AND k.rn=1
 LEFT JOIN HOSOKETTHUC closed ON closed.MaHV=h.MaHV
 WHERE t.rn=1 GROUP BY u.DonVi,t.NamHoc
)
SELECT x.DonVi,x.NamHoc,x.SoHocVien,x.SoDuDieuKien,
 ISNULL(n.SoTrongNguon,0) AS SoTrongNguon,
 ISNULL(p.ChiTieuNguon,0) AS ChiTieuNguon,
 CAST(1.0*x.SoDuDieuKien/NULLIF(p.ChiTieuNguon,0) AS decimal(9,2)) AS ChiSoNguon
FROM tong_hop x
LEFT JOIN ke_hoach p ON p.DonVi=x.DonVi AND p.NamHoc=x.NamHoc
LEFT JOIN trong_nguon n ON n.DonVi=x.DonVi AND n.NamHoc=x.NamHoc;
GO
