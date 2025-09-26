# app.py
from flask import Flask, render_template
from flask_smorest import Api
from dotenv import load_dotenv
import os, hashlib, glob, shutil
import libsql

load_dotenv()  # .env 로드

app = Flask(__name__)

# Swagger 설정
app.config['API_TITLE'] = 'Posts API List'
app.config['API_VERSION'] = '1.0'
app.config['OPENAPI_VERSION'] = '3.0.2'
app.config['OPENAPI_URL_PREFIX'] = '/'
app.config['OPENAPI_SWAGGER_UI_PATH'] = '/swagger-ui'
app.config['OPENAPI_SWAGGER_UI_URL'] = 'https://cdn.jsdelivr.net/npm/swagger-ui-dist/'

# Turso 환경변수
DB_SYNC_URL = os.getenv("TURSO_DATABASE_URL") or os.getenv("LIBSQL_DB_URL")
DB_AUTH     = os.getenv("TURSO_AUTH_TOKEN")   or os.getenv("LIBSQL_AUTH_TOKEN")

def _local_replica_path() -> str:
    """DB URL 해시 → 로컬 DB 파일명"""
    if not DB_SYNC_URL:
        return "app.db"
    h = hashlib.sha1(DB_SYNC_URL.encode()).hexdigest()[:8]
    return f"app_{h}.db"

def _cleanup_local_replica(local_file: str) -> None:
    """로컬 DB 파일/폴더 삭제"""
    for p in glob.glob(local_file + "*"):
        try:
            if os.path.isdir(p):
                shutil.rmtree(p)
            else:
                os.remove(p)
        except Exception:
            pass

def get_conn():
    """DB 연결 (꼬이면 초기화 후 재시도)"""
    if not DB_SYNC_URL or not DB_AUTH:
        raise RuntimeError("DB 환경변수(TURSO_*, LIBSQL_*) 필요")

    local_file = _local_replica_path()
    try:
        return libsql.connect(local_file, sync_url=DB_SYNC_URL, auth_token=DB_AUTH)
    except ValueError as e:
        if "invalid local state" in str(e) or "metadata file exists" in str(e):
            _cleanup_local_replica(local_file)
            return libsql.connect(local_file, sync_url=DB_SYNC_URL, auth_token=DB_AUTH)
        raise

def init_db():
    """posts 테이블 생성"""
    conn = get_conn()
    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS posts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title   TEXT NOT NULL,
                content TEXT NOT NULL,
                rating  INTEGER NOT NULL
            );
        """)
        try:
            conn.sync()  # 원격 동기화 (실패 무시)
        except Exception:
            pass
    finally:
        try:
            conn.close()
        except:
            pass

# import 시 1회 실행
init_db()

# 블루프린트 등록
from post_routes import create_posts_blueprint
api = Api(app)
api.register_blueprint(create_posts_blueprint(get_conn))

# 뷰
@app.route('/blogs')
def manage_blogs():
    return render_template('posts.html')

# DB 상태 확인
@app.route('/db-ping')
def db_ping():
    info = {
        "has_url": bool(DB_SYNC_URL),
        "has_token": bool(DB_AUTH),
        "url_prefix": (DB_SYNC_URL[:28] + "...") if DB_SYNC_URL else None,
        "local_file": _local_replica_path(),
    }
    conn = None
    try:
        conn = get_conn()
        try:
            conn.sync()
        except Exception:
            pass

        one = conn.execute("SELECT 1").fetchone()[0]
        tables = [r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
        ).fetchall()]
        info.update({"ok": True, "select_1": one, "tables": tables})
        return info, 200
    except Exception as e:
        info.update({"ok": False, "error": str(e)})
        return info, 500
    finally:
        try:
            if conn:
                conn.close()
        except:
            pass

# 캐시 방지
@app.after_request
def add_no_cache_headers(resp):
    resp.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    resp.headers["Pragma"] = "no-cache"
    resp.headers["Expires"] = "0"
    return resp

if __name__ == '__main__':
    app.run(debug=True)  # 로컬 실행
