import os
import random
import json
from flask import Flask, render_template, request, redirect, url_for, flash, session
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user

app = Flask(__name__)
app.config['SECRET_KEY'] = 'your_secret_key'  # セッションに必要です
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///quiz.db'
db = SQLAlchemy(app)

# --- データベースモデル ---
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(150), unique=True, nullable=False)
    password = db.Column(db.String(150), nullable=False)

class QuizResult(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    genre = db.Column(db.String(50))
    score = db.Column(db.Integer)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))

# ログイン管理の設定
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# --- クイズのロジック ---

# 1. クイズ開始（ジャンルを選んだ直後）
@app.route('/start_quiz/<genre>')
@login_required
def start_quiz(genre):
    # JSONファイルを読み込む
    try:
        with open('questions.json', 'r', encoding='utf-8') as f:
            all_data = json.load(f)
            # 指定されたジャンルの問題を全件取得
            questions_list = all_data.get(genre, [])
    except FileNotFoundError:
        return "questions.json が見つかりません。"

    if not questions_list:
        return f"{genre} の問題データが空です。"

    # ランダムに最大10問選ぶ
    selected = random.sample(questions_list, min(len(questions_list), 10))

    # セッションにクイズの状態を保存
    session['quiz_questions'] = selected
    session['current_index'] = 0
    session['total_correct'] = 0
    session['current_genre'] = "数学" if genre == "math" else "言語"

    return redirect(url_for('show_question'))

# 2. 問題を表示する
@app.route('/show_question')
@login_required
def show_question():
    questions = session.get('quiz_questions', [])
    index = session.get('current_index', 0)

    # 10問解き終わったら終了画面へ
    if index >= len(questions):
        return redirect(url_for('finalize_quiz'))

    current_q = questions[index]
    
    # 選択肢をシャッフル
    choices = current_q['choices']
    random.shuffle(choices)

    return render_template('index.html', 
                           question=current_q['question'], 
                           choices=choices, 
                           correct=current_q['answer'],
                           q_num=index + 1)

# 3. 回答を判定して次へ行く
@app.route('/answer', methods=['POST'])
@login_required
def answer():
    user_choice = request.form.get('choice')
    correct_answer = request.form.get('correct_answer')

    # 正解ならセッションのカウントを増やす
    if user_choice == correct_answer:
        session['total_correct'] = session.get('total_correct', 0) + 1

    # 次の問題へインデックスを進める
    session['current_index'] = session.get('current_index', 0) + 1
    
    return redirect(url_for('show_question'))

# 4. 10問終了後の結果保存と表示
@app.route('/finalize_quiz')
@login_required
def finalize_quiz():
    score = session.get('total_correct', 0)
    genre = session.get('current_genre', '不明')

    # データベースに結果を保存
    new_result = QuizResult(genre=genre, score=score, user_id=current_user.id)
    db.session.add(new_result)
    db.session.commit()

    # 累計スコアを計算
    total_score = db.session.query(db.func.sum(QuizResult.score)).filter(QuizResult.user_id == current_user.id).scalar() or 0

    return render_template('result.html', score=score, total_score=total_score, genre=genre)

# --- その他の基本ルート（ログインなど） ---
@app.route('/')
def index():
    return render_template('home.html')

@app.route('/select_genre')
@login_required
def select_genre():
    return render_template('select_genre.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        user = User.query.filter_by(username=request.form.get('username')).first()
        if user and user.password == request.form.get('password'):
            login_user(user)
            return redirect(url_for('select_genre'))
        flash('ログインに失敗しました')
    return render_template('login.html')

@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == 'POST':
        new_user = User(username=request.form.get('username'), password=request.form.get('password'))
        db.session.add(new_user)
        db.session.commit()
        return redirect(url_for('login'))
    return render_template('signup.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('index'))


@app.route('/mypage')
@login_required
def mypage():
    # ログイン中のユーザーの過去の成績をすべて取得（新しい順）
    history = QuizResult.query.filter_by(user_id=current_user.id).order_by(QuizResult.id.desc()).all()
    
    # これまでに解いた全正解数の合計を計算
    total_correct = db.session.query(db.func.sum(QuizResult.score)).filter(QuizResult.user_id == current_user.id).scalar() or 0
    
    return render_template('mypage.html', history=history, total_correct=total_correct)   

import feedparser

@app.route('/current_affairs')
@login_required
def current_affairs():
    # Google NewsのRSS（日本版・主要ニュース）
    rss_url = "https://news.google.com/rss?hl=ja&gl=JP&ceid=JP:ja"
    feed = feedparser.parse(rss_url)
    
    # ニュースのリストを取得
    news_list = feed.entries
    
    if not news_list:
        return "ニュースを取得できませんでした。"

    # ランダムに1件選ぶ
    selected_news = random.choice(news_list)
    
    # ニュースのタイトルとURLを渡す
    return render_template('news.html', 
                           title=selected_news.title, 
                           link=selected_news.link, 
                           published=selected_news.published)

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    app.run(debug=True)

 