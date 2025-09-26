from flask import request, jsonify
from flask_smorest import Blueprint, abort

def create_posts_blueprint(get_conn):
    blp = Blueprint('posts', __name__, description='posts api', url_prefix='/posts')

    # /posts  (GET: 목록, POST: 생성)
    @blp.route('/', methods=['GET', 'POST'])
    def posts():
        conn = get_conn()
        try:
            if request.method == 'GET':
                rows = conn.execute(
                    "SELECT id, title, content, rating FROM posts ORDER BY id DESC"
                ).fetchall()
                data = [{
                    'id': r[0],
                    'title': r[1],
                    'content': r[2],
                    'rating': int(r[3] or 0)
                } for r in rows]
                return jsonify(data)

            # POST
            body = request.get_json() or {}
            title = (body.get('title') or '').strip()
            content = (body.get('content') or '').strip()
            try:
                rating = int(body.get('rating') or 0)
            except ValueError:
                abort(400, message="Rating must be an integer.")

            if not title or not content:
                abort(400, message="Title and content cannot be empty.")
            if rating < 1 or rating > 5:
                abort(400, message="Rating must be 1~5.")

            conn.execute(
                "INSERT INTO posts (title, content, rating) VALUES (?, ?, ?)",
                (title, content, rating)
            )
            conn.commit()

            new_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]

            return jsonify({
                'message': 'Post created successfully.',
                'id': new_id, 'title': title, 'content': content, 'rating': rating
            }), 201
        finally:
            try: conn.close()
            except: pass

    # /posts/<id>  (GET: 조회, PUT: 수정, DELETE: 삭제)
    @blp.route('/<int:post_id>', methods=['GET', 'PUT', 'DELETE'])
    def post(post_id):
        conn = get_conn()
        try:
            if request.method == 'GET':
                row = conn.execute(
                    "SELECT id, title, content, rating FROM posts WHERE id = ?",
                    (post_id,)
                ).fetchone()
                if not row:
                    abort(404, message="Post not found.")
                return jsonify({
                    "id": row[0],
                    "title": row[1],
                    "content": row[2],
                    "rating": int(row[3] or 0)
                })

            elif request.method == 'PUT':
                body = request.get_json() or {}
                title = (body.get('title') or '').strip()
                content = (body.get('content') or '').strip()
                if not title or not content:
                    abort(400, message="Title and content cannot be empty.")
                if 'rating' not in body:
                    abort(400, message="Rating is required.")
                try:
                    r = int(body.get('rating'))
                except (TypeError, ValueError):
                    abort(400, message="Rating must be an integer.")
                if r < 1 or r > 5:
                    abort(400, message="Rating must be 1~5.")

                # 존재 확인
                exists = conn.execute(
                    "SELECT 1 FROM posts WHERE id = ?",
                    (post_id,)
                ).fetchone()
                if not exists:
                    abort(404, message="Post not found.")

                # 업데이트
                conn.execute(
                    "UPDATE posts SET title = ?, content = ?, rating = ? WHERE id = ?",
                    (title, content, r, post_id)
                )
                conn.commit()

                changed = conn.execute("SELECT changes()").fetchone()[0]
                return jsonify({
                    'message': 'Post updated successfully.' if changed else 'No changes (fields identical).',
                    'updated': bool(changed),
                    'id': post_id,
                    'title': title,
                    'content': content,
                    'rating': r
                }), 200

            elif request.method == 'DELETE':
                conn.execute("DELETE FROM posts WHERE id = ?", (post_id,))
                conn.commit()

                changed = conn.execute("SELECT changes()").fetchone()[0]
                if changed == 0:
                    abort(404, message="Post not found.")
                return jsonify({'message': 'Post deleted successfully.'})
        finally:
            try: conn.close()
            except: pass

    return blp
