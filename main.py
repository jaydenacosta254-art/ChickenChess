"""
Skipper's Cinema: a small Flask site that displays movies stored in SQLite.
Fill the database with:  python harvester.py popular --pages 5
Run the site with:       python main.py
"""
import os
import json
from flask import Flask, render_template, request
from flask_sqlalchemy import SQLAlchemy

app = Flask(__name__)
basedir = os.path.abspath(os.path.dirname(__file__))
app.config['SQLALCHEMY_DATABASE_URI'] = os.environ.get(
    'DATABASE_URL', 'sqlite:///' + os.path.join(basedir, 'movies.db'))
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db = SQLAlchemy(app)


# ------------------------------------------------------------------ models
class Category(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)


class Entities(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(300), nullable=False)
    thumbnail = db.Column(db.String(500), default='')
    category_id = db.Column(db.Integer, db.ForeignKey('category.id'))
    category = db.relationship('Category', backref='entities')


class Video(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(300), nullable=False)
    description = db.Column(db.Text, default='')
    video_src = db.Column(db.String(500), default='')       # trailer embed url
    isMovie = db.Column(db.Integer, default=1)
    release_date = db.Column(db.String(20), default='')
    views = db.Column(db.Integer, default=0)
    duration = db.Column(db.String(30), default='')
    season = db.Column(db.Integer, default=0)
    episode = db.Column(db.Integer, default=0)
    rating = db.Column(db.String(10), default='')
    quality = db.Column(db.String(20), default='')
    video_id = db.Column(db.Integer, db.ForeignKey('entities.id'))  # the entity it belongs to
    entity = db.relationship('Entities', backref='videos')
    watch_link = db.Column(db.String(500), default='')
    watch_providers = db.Column(db.Text, default='')         # JSON string


with app.app_context():
    db.create_all()


# ------------------------------------------------------------------ routes
@app.route('/')
def index():
    q = request.args.get('q', '').strip()
    genre = request.args.get('genre', type=int)
    page = request.args.get('page', 1, type=int)

    query = Video.query.join(Entities, Video.video_id == Entities.id)
    if q:
        query = query.filter(Video.title.ilike(f'%{q}%'))
    if genre:
        query = query.filter(Entities.category_id == genre)

    pagination = query.order_by(Video.release_date.desc(), Video.id.desc()) \
                      .paginate(page=page, per_page=24, error_out=False)
    categories = Category.query.order_by(Category.name).all()
    return render_template('index.html', pagination=pagination,
                           categories=categories, q=q, genre=genre)


@app.route('/movie/<int:video_id>')
def movie(video_id):
    video = db.get_or_404(Video, video_id)
    video.views = (video.views or 0) + 1
    db.session.commit()
    try:
        providers = json.loads(video.watch_providers) if video.watch_providers else {}
    except ValueError:
        providers = {}
    return render_template('movie.html', video=video, providers=providers)


if __name__ == '__main__':
    app.run(debug=True)
