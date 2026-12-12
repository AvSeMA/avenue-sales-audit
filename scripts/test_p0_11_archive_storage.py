"""Synthetic-only archive format, wrong-key/tamper rejection and independent restore."""
import pathlib
import tempfile
import secrets
import subprocess
import psycopg
from scripts.p0_11_archive_storage import export,pack,restore_verified,verify_sql_restore

dsn="postgresql://postgres:fixture@127.0.0.1:5432/postgres"
with psycopg.connect(dsn) as db:
    db.execute("""CREATE TABLE public.source_records(record_id bigint PRIMARY KEY,section_id integer,
       record_kind text,record_key text,update_policy text);
       CREATE TABLE public.source_record_versions(version_id bigint PRIMARY KEY,record_id bigint,
       version_no integer,captured_at timestamptz,source_updated_at timestamptz,
       content_hash text,raw_payload jsonb,normalized_snapshot jsonb);
       INSERT INTO source_records VALUES (1,17,'fixture','1','A1'),(2,4,'fixture','2','A2'),(3,2,'fixture','3','A1');
       INSERT INTO source_record_versions
       SELECT 100*r.record_id+n,r.record_id,n,'2026-01-01 00:00:00+00'::timestamptz,
       NULL,'synthetic',jsonb_build_object('fixture',n),jsonb_build_object('test',true)
       FROM source_records r CROSS JOIN generate_series(1,3) n;""")
    db.commit()
    db.read_only=True
    db.isolation_level=psycopg.IsolationLevel.REPEATABLE_READ
    with tempfile.TemporaryDirectory() as tmp:
        root=pathlib.Path(tmp)
        info=export(db,root)
        assert info["rows"]==2
        key=root/"key"; key.write_text(secrets.token_hex(48)+"\n")
        archive=root/"archive.gpg"
        pack(root,archive,key)
        restored=restore_verified(archive,key,info,root/"restored")
        verify_sql_restore(root/"restored",restored)
        wrong=root/"wrong"; wrong.write_text(secrets.token_hex(48)+"\n")
        try:
            restore_verified(archive,wrong,info,root/"wrong_restore")
        except subprocess.CalledProcessError:
            pass
        else:
            raise AssertionError("wrong key accepted")
        broken=root/"broken.gpg"
        b=bytearray(archive.read_bytes()); b[len(b)//2]^=127; broken.write_bytes(b)
        try:
            restore_verified(broken,key,info,root/"broken_restore")
        except (subprocess.CalledProcessError,RuntimeError):
            pass
        else:
            raise AssertionError("corruption accepted")
        db.rollback()
        print("PASS: archive selection, encrypted roundtrip, wrong-key and corruption rejection")
