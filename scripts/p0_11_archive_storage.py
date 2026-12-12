"""Cold archive format v1. Export read-only; never delete from production."""
import base64
import hashlib
import json
import os
import pathlib
import subprocess
import tempfile
import urllib.request
from urllib.parse import urlsplit,unquote
import psycopg

REF="yhiigmcaejbkeqprzyvi"
SELECTION="""WITH ranked AS (
 SELECT v.version_id,row_number() OVER(PARTITION BY v.record_id ORDER BY v.version_no DESC) rn
 FROM public.source_record_versions v JOIN public.source_records s USING(record_id)
 WHERE s.update_policy='A1' AND s.section_id IN(8,17,18,19,26)
) SELECT v.* FROM public.source_record_versions v JOIN ranked r USING(version_id) WHERE r.rn>1"""
COLUMNS=("version_id","record_id","version_no","captured_at","source_updated_at","content_hash","raw_payload","normalized_snapshot")
BUCKET="avenue-history-private"

def sha(path):
    with open(path,"rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()

def export(db,directory):
    directory=pathlib.Path(directory)
    with db.cursor() as cur:
        cur.execute("SET LOCAL timezone='UTC'")
        cur.execute("SET LOCAL datestyle='ISO, MDY'")
        point=cur.execute("SELECT transaction_timestamp()").fetchone()[0].isoformat()
        # Canonical row hash and exact parent identity evidence, sorted.
        manifest=cur.execute("SELECT count(*), encode(sha256(convert_to(coalesce(string_agg(encode(sha256(convert_to(to_jsonb(v)::text,'UTF8')),'hex'),'' ORDER BY version_id),''),'UTF8')),'hex') FROM ("+SELECTION+") v").fetchone()
        if manifest[0]<=0:
            raise RuntimeError("empty_selection")
        for name,query in [("history.copy","SELECT "+",".join(COLUMNS)+" FROM ("+SELECTION+") v ORDER BY version_id"),
                           ("parents.copy","SELECT DISTINCT s.record_id,s.section_id,s.record_kind,s.record_key,s.update_policy FROM public.source_records s JOIN ("+SELECTION+") v USING(record_id) ORDER BY s.record_id")]:
            with open(directory/name,"wb") as out,cur.copy("COPY ("+query+") TO STDOUT WITH (FORMAT binary)") as copy:
                for block in copy:
                    out.write(block)
    info={"format":"avenue-cold-pg17-v1","snapshot_utc":point,"columns":COLUMNS,
          "rows":manifest[0],"ordered_row_sha256":manifest[1],"history_sha256":sha(directory/"history.copy"),
          "parents_sha256":sha(directory/"parents.copy")}
    (directory/"manifest.json").write_text(json.dumps(info,sort_keys=True),encoding="utf-8")
    return info

def pack(directory,output,key):
    # All unencrypted temporary files remain on the isolated runner.
    tar=directory/"bundle.tar.gz"
    subprocess.run(["tar","-czf",str(tar),"-C",str(directory),"history.copy","parents.copy","manifest.json"],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    subprocess.run(["gpg","--batch","--yes","--pinentry-mode","loopback","--passphrase-file",str(key),
                    "--cipher-algo","AES256","--symmetric","--output",str(output),str(tar)],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    if output.stat().st_size>49_000_000:
        raise RuntimeError("archive_exceeds_free_file_limit")

def restore_verified(archive,key,expected,directory):
    directory.mkdir(mode=0o700)
    tar=directory/"bundle.tar.gz"
    subprocess.run(["gpg","--batch","--yes","--pinentry-mode","loopback","--passphrase-file",str(key),"--decrypt","--output",str(tar),str(archive)],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    import tarfile
    with tarfile.open(tar,"r:gz") as t:
        if sorted(t.getnames())!=["history.copy","manifest.json","parents.copy"] or any(not x.isfile() for x in t.getmembers()):
            raise RuntimeError("unexpected_archive_members")
        t.extractall(directory,filter="data")
    actual=json.loads((directory/"manifest.json").read_text())
    if actual!=json.loads(json.dumps(expected)) or sha(directory/"history.copy")!=actual["history_sha256"] or sha(directory/"parents.copy")!=actual["parents_sha256"]:
        raise RuntimeError("archive_digest_mismatch")
    return actual

def storage_request(method,name,token,publishable,body=None):
    url="https://"+REF+".supabase.co/storage/v1/object/"+("authenticated/" if method=="GET" else "")+BUCKET+"/"+name
    req=urllib.request.Request(url,data=body,method=method,headers={"Authorization":"Bearer "+token,
        "apikey":publishable,"Content-Type":"application/octet-stream","x-upsert":"false","Cache-Control":"no-store"})
    # No redirect may forward credentials to a different host.
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*args,**kwargs):
            return None
    with urllib.request.build_opener(NoRedirect()).open(req,timeout=120) as response:
        return response.read(50_000_001)

def main():
    dsn=os.environ["SOURCE_DATABASE_URL"]
    u=urlsplit(dsn)
    if u.path!="/postgres" or u.port!=5432 or not ((u.hostname or "").endswith(".pooler.supabase.com") and unquote(u.username or "")=="postgres."+REF or u.hostname=="db."+REF+".supabase.co" and u.username=="postgres"):
        raise RuntimeError("unexpected_source")
    token=os.environ["ARCHIVE_STORAGE_JWT"]
    pub=os.environ["ARCHIVE_STORAGE_PUBLISHABLE_KEY"]
    password=os.environ["ARCHIVE_ENCRYPTION_PASSPHRASE"]
    if len(password)<40 or not token or not pub:
        raise RuntimeError("missing_archive_credentials")
    # The server verifies JWT signatures. Here we also reject privileged keys.
    jwt=token.split(".")
    if len(jwt)!=3:
        raise RuntimeError("archive_user_jwt_required")
    claims=json.loads(base64.urlsafe_b64decode(jwt[1]+"="*(-len(jwt[1])%4)))
    if claims.get("role")!="authenticated" or not claims.get("sub"):
        raise RuntimeError("archive_user_jwt_required")
    os.umask(0o077)
    with tempfile.TemporaryDirectory() as temp:
        root=pathlib.Path(temp)
        key=root/"key"; key.write_text(password+"\n")
        with psycopg.connect(dsn,sslmode="require",connect_timeout=15) as db:
            db.read_only=True
            db.isolation_level=psycopg.IsolationLevel.REPEATABLE_READ
            if not db.execute("SELECT pg_try_advisory_lock_shared(704202605,1)").fetchone()[0]:
                raise RuntimeError("collector_active")
            private=db.execute("SELECT public FROM storage.buckets WHERE id=%s",(BUCKET,)).fetchone()
            if private!=(False,):
                raise RuntimeError("archive_bucket_not_private")
            info=export(db,root)
            db.rollback()
        encrypted=root/"archive.gpg"
        pack(root,encrypted,key)
        digest=sha(encrypted)
        name="v1/"+info["ordered_row_sha256"]+"-"+digest+".gpg"
        storage_request("POST",name,token,pub,encrypted.read_bytes())
        downloaded=root/"download.gpg"
        downloaded.write_bytes(storage_request("GET",name,token,pub))
        if sha(downloaded)!=digest:
            raise RuntimeError("uploaded_ciphertext_mismatch")
        restore_verified(downloaded,key,info,root/"restored")
        # No production cutover. Report only metadata; no raw content.
        print("PASS: persisted encrypted object, download, authenticated decryption and file digests")
        print(json.dumps({"object":name,"cipher_sha256":digest,"bytes":encrypted.stat().st_size,"rows":info["rows"],
                          "snapshot_utc":info["snapshot_utc"],"ordered_row_sha256":info["ordered_row_sha256"]}))
        print("PARTIAL: independent SQL restore, off-project backup, key recovery and cutover still required")

if __name__=="__main__":
    try:
        main()
    except Exception as exc:
        print("FAIL:",type(exc).__name__,getattr(exc,"sqlstate",None) or "-")
        raise SystemExit(1) from None
