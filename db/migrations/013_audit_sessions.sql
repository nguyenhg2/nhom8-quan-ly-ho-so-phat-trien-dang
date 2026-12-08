-- Keep the session identifier on audit rows after a login session expires or is deleted.
-- Existing rows have no reliable session identifier and remain NULL.
ALTER TABLE NHATKYTHAOTAC ADD PhienId CHAR(64) NULL;
GO
CREATE INDEX IX_NHATKY_USER_SESSION ON NHATKYTHAOTAC(NguoiDungId,PhienId,Id DESC);
GO
