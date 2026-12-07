"""Encrypted and restore-tested SQL Server Express backups."""

from __future__ import annotations

import hashlib
import os
import re
import uuid
from pathlib import Path

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from ..config import DB_NAME, ROOT, ensure_secret
from ..repositories.database import connect, transaction
from .workflow import audit

MAGIC = b"HTTTBAK1"
CHUNK = 1024 * 1024


def sql_literal(value: str) -> str:
    return "N'" + value.replace("'", "''") + "'"


def backup_directory(cursor) -> Path:
    directory = ROOT / "data" / "backups"
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def drain(cursor) -> None:
    while cursor.nextset():
        pass


def encryption_key() -> bytes:
    return hashlib.sha256(
        ensure_secret("HTTT_BACKUP_FILE_KEY").encode("utf-8")
    ).digest()


def encrypt_file(source: Path, destination: Path) -> None:
    nonce = os.urandom(12)
    encryptor = Cipher(algorithms.AES(encryption_key()), modes.GCM(nonce)).encryptor()
    try:
        with source.open("rb") as original, destination.open("xb") as result:
            result.write(MAGIC + nonce)
            while data := original.read(CHUNK):
                result.write(encryptor.update(data))
            result.write(encryptor.finalize())
            result.write(encryptor.tag)
    except Exception:
        destination.unlink(missing_ok=True)
        raise


def decrypt_file(source: Path, destination: Path) -> None:
    size = source.stat().st_size
    if size < len(MAGIC) + 12 + 16:
        raise RuntimeError("Tệp sao lưu mã hóa không hợp lệ")
    try:
        with source.open("rb") as original, destination.open("xb") as result:
            if original.read(len(MAGIC)) != MAGIC:
                raise RuntimeError("Tệp sao lưu không đúng định dạng")
            nonce = original.read(12)
            original.seek(-16, 2)
            tag = original.read(16)
            original.seek(len(MAGIC) + 12)
            remaining = size - len(MAGIC) - 12 - 16
            decryptor = Cipher(
                algorithms.AES(encryption_key()), modes.GCM(nonce, tag)
            ).decryptor()
            while remaining:
                data = original.read(min(CHUNK, remaining))
                if not data:
                    raise RuntimeError("Tệp sao lưu bị cắt cụt")
                result.write(decryptor.update(data))
                remaining -= len(data)
            result.write(decryptor.finalize())
    except Exception:
        destination.unlink(missing_ok=True)
        raise


def file_hash(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def create_backup(user: dict) -> dict:
    return _create_backup(user, log=False)


def create_log_backup(user: dict) -> dict:
    """Back up a FULL recovery transaction log after an initial full backup."""
    return _create_backup(user, log=True)


def _create_backup(user: dict, log: bool) -> dict:
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,100}", DB_NAME):
        raise ValueError("Tên cơ sở dữ liệu không hợp lệ")
    if log:
        with connect() as connection:
            has_full = (
                connection.cursor()
                .execute("SELECT 1 FROM NHATKYSAOLUU WHERE LoaiSaoLuu=N'Đầy đủ mã hóa'")
                .fetchone()
            )
        if not has_full:
            raise RuntimeError("Cần tạo bản sao lưu đầy đủ trước khi sao lưu nhật ký")

    extension = ".trn" if log else ".bak"
    backup_kind = "LOG" if log else "DATABASE"
    label = "Nhật ký mã hóa" if log else "Đầy đủ mã hóa"
    action = "BACKUP_LOG" if log else "BACKUP"
    with connect("master", autocommit=True) as connection:
        cursor = connection.cursor()
        if log:
            recovery = cursor.execute(
                "SELECT recovery_model_desc FROM sys.databases WHERE name=?", DB_NAME
            ).fetchval()
            if recovery != "FULL":
                raise RuntimeError("CSDL chưa ở chế độ phục hồi FULL")
        else:
            cursor.execute(f"ALTER DATABASE [{DB_NAME}] SET RECOVERY FULL")
        directory = backup_directory(cursor)
        identifier = uuid.uuid4().hex[:12]
        plaintext = directory / f"{DB_NAME}_{identifier}{extension}"
        encrypted = directory / f"{DB_NAME}_{identifier}{extension}.enc"
        try:
            cursor.execute(
                f"BACKUP {backup_kind} [{DB_NAME}] TO DISK={sql_literal(str(plaintext))} WITH INIT,CHECKSUM"
            )
            drain(cursor)
            cursor.execute(
                f"RESTORE VERIFYONLY FROM DISK={sql_literal(str(plaintext))} WITH CHECKSUM"
            )
            drain(cursor)
            encrypt_file(plaintext, encrypted)
        finally:
            plaintext.unlink(missing_ok=True)
    digest = file_hash(encrypted)
    with transaction() as connection:
        cursor = connection.cursor()
        cursor.execute(
            "INSERT NHATKYSAOLUU(LoaiSaoLuu,TepSaoLuu,MaBamTep,KetQua) OUTPUT inserted.Id VALUES(?,?,?,N'Đã kiểm tra')",
            label,
            str(encrypted),
            digest,
        )
        identity = cursor.fetchone()[0]
        audit(cursor, user, action, "NHATKYSAOLUU", str(identity))
    return {"id": identity, "path": str(encrypted), "sha256": digest, "verified": True}


def restore_test(backup_id: int, user: dict) -> dict:
    with connect() as connection:
        record = (
            connection.cursor()
            .execute(
                "SELECT TepSaoLuu,MaBamTep FROM NHATKYSAOLUU WHERE Id=?", backup_id
            )
            .fetchone()
        )
    if not record:
        raise ValueError("Không tìm thấy bản sao lưu")
    encrypted = Path(record[0])
    with connect("master", autocommit=True) as connection:
        cursor = connection.cursor()
        directory = backup_directory(cursor)
        if (
            encrypted.resolve().parent != directory.resolve()
            or not encrypted.name.startswith(DB_NAME + "_")
            or encrypted.suffixes[-2:] != [".bak", ".enc"]
        ):
            raise ValueError("Đường dẫn sao lưu không thuộc hệ thống")
        if not encrypted.is_file() or file_hash(encrypted) != record[1]:
            raise RuntimeError("Tệp sao lưu thiếu hoặc mã băm không khớp")
        temporary = "HTTT_PTD_Restore_" + uuid.uuid4().hex[:10]
        plaintext = directory / f"{temporary}.bak"
        try:
            decrypt_file(encrypted, plaintext)
            data_path = cursor.execute(
                "SELECT CONVERT(NVARCHAR(4000),SERVERPROPERTY('InstanceDefaultDataPath'))"
            ).fetchval()
            if not data_path:
                raise RuntimeError("SQL Server không có thư mục dữ liệu mặc định")
            file_list = cursor.execute(
                f"RESTORE FILELISTONLY FROM DISK={sql_literal(str(plaintext))}"
            )
            columns = [column[0] for column in file_list.description]
            files = [dict(zip(columns, item)) for item in file_list.fetchall()]
            moves = []
            for index, item in enumerate(files):
                extension = (
                    ".ldf" if item["Type"] == "L" else ".mdf" if index == 0 else ".ndf"
                )
                target = Path(data_path) / f"{temporary}_{index}{extension}"
                moves.append(
                    f"MOVE {sql_literal(item['LogicalName'])} TO {sql_literal(str(target))}"
                )
            if not moves:
                raise RuntimeError("Bản sao lưu không có tệp dữ liệu")
            try:
                cursor.execute(
                    f"RESTORE DATABASE [{temporary}] FROM DISK={sql_literal(str(plaintext))} WITH RECOVERY,{','.join(moves)}"
                )
                drain(cursor)
                cursor.execute(f"DBCC CHECKDB([{temporary}]) WITH NO_INFOMSGS")
                drain(cursor)
            finally:
                if cursor.execute("SELECT DB_ID(?)", temporary).fetchval():
                    cursor.execute(
                        f"ALTER DATABASE [{temporary}] SET SINGLE_USER WITH ROLLBACK IMMEDIATE"
                    )
                    cursor.execute(f"DROP DATABASE [{temporary}]")
        finally:
            plaintext.unlink(missing_ok=True)
    with transaction() as connection:
        cursor = connection.cursor()
        cursor.execute(
            "UPDATE NHATKYSAOLUU SET NgayThuPhucHoi=SYSUTCDATETIME(),KetQua=N'Phục hồi thử đạt' WHERE Id=?",
            backup_id,
        )
        audit(cursor, user, "RESTORE_TEST", "NHATKYSAOLUU", str(backup_id))
    return {"ok": True, "backup_id": backup_id, "sha256": record[1]}
