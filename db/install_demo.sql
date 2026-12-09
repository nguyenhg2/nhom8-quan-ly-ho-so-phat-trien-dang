-- Chạy sqlcmd tại thư mục gốc dự án.
:On Error exit
SET ANSI_NULLS ON; SET ANSI_PADDING ON; SET ANSI_WARNINGS ON; SET ARITHABORT ON; SET CONCAT_NULL_YIELDS_NULL ON; SET QUOTED_IDENTIFIER ON; SET NUMERIC_ROUNDABORT OFF;
GO
USE master;
GO
IF DB_ID(N'$(DatabaseName)') IS NOT NULL THROW 51020, N'Database already exists; choose another DatabaseName.', 1;
GO
CREATE DATABASE [$(DatabaseName)];
GO
USE [$(DatabaseName)];
GO
:r db/schema.sql
:r db/academic_period.sql
:r db/class_catalog.sql
:r db/inspections.sql
DECLARE @secret NVARCHAR(100)=CONVERT(NVARCHAR(36),NEWID())+CONVERT(NVARCHAR(36),NEWID());
EXEC(N'CREATE MASTER KEY ENCRYPTION BY PASSWORD = ''' + @secret + N'''');
GO
CREATE CERTIFICATE HoSoCert WITH SUBJECT = N'Mã hóa lý lịch hồ sơ phát triển Đảng';
GO
CREATE SYMMETRIC KEY HoSoAES WITH ALGORITHM = AES_256 ENCRYPTION BY CERTIFICATE HoSoCert;
GO
:r db/demo_data.sql
:r db/staff_roles.sql
