from flask import Flask, render_template, request, redirect, url_for, flash, send_file, session
import sqlite3
import random
from datetime import datetime
import csv
import io
from functools import wraps
from itertools import combinations

app = Flask(__name__)
app.secret_key = 'supersecretkey'


# Декоратор для админки
def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'admin' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)

    return decorated_function


# Инициализация базы данных
def init_db():
    with sqlite3.connect('tournament.db') as conn:
        c = conn.cursor()
        c.execute('''CREATE TABLE IF NOT EXISTS players (id INTEGER PRIMARY KEY, name TEXT UNIQUE)''')
        c.execute('''CREATE TABLE IF NOT EXISTS disciplines (id INTEGER PRIMARY KEY, name TEXT)''')
        c.execute(
            '''CREATE TABLE IF NOT EXISTS registrations (id INTEGER PRIMARY KEY, player_id INTEGER, discipline_id INTEGER)''')
        c.execute(
            '''CREATE TABLE IF NOT EXISTS tournaments (id INTEGER PRIMARY KEY, discipline_id INTEGER, date TEXT)''')
        c.execute(
            '''CREATE TABLE IF NOT EXISTS matches (id INTEGER PRIMARY KEY, tournament_id INTEGER, player1_id INTEGER, player2_id INTEGER, result TEXT, points_player1 INTEGER, points_player2 INTEGER)''')
        c.execute(
            '''CREATE TABLE IF NOT EXISTS results (id INTEGER PRIMARY KEY, tournament_id INTEGER, player_id INTEGER, points INTEGER, place INTEGER)''')
        c.execute(
            '''CREATE TABLE IF NOT EXISTS standings (id INTEGER PRIMARY KEY, player_id INTEGER, discipline_id INTEGER, games INTEGER, wins INTEGER, losses INTEGER, draws INTEGER, points INTEGER)''')

        # Добавление дисциплин
        disciplines = ['Mortal Kombat 1', 'Покер', 'Нарды', 'Дартс', 'Настольный теннис', 'FIFA 2025']
        c.execute('SELECT name FROM disciplines')
        existing = [row[0] for row in c.fetchall()]
        for d in disciplines:
            if d not in existing:
                c.execute('INSERT INTO disciplines (name) VALUES (?)', (d,))
        conn.commit()


# Главная страница
@app.route('/')
def index():
    with sqlite3.connect('tournament.db') as conn:
        c = conn.cursor()
        c.execute('SELECT id, name FROM disciplines')
        disciplines = c.fetchall()

        # Получаем турниры и пары для каждой дисциплины
        discipline_pairs = {}
        for discipline in disciplines:
            discipline_id, discipline_name = discipline
            c.execute('''SELECT t.id
                         FROM tournaments t 
                         WHERE t.discipline_id = ? AND EXISTS (
                             SELECT 1 FROM matches m 
                             WHERE m.tournament_id = t.id AND m.result = 'pending'
                         )
                         ORDER BY t.date DESC LIMIT 1''', (discipline_id,))
            tournament = c.fetchone()
            pairs = []
            if tournament:
                tournament_id = tournament[0]
                c.execute('''SELECT p1.name, p2.name 
                             FROM matches m 
                             JOIN players p1 ON m.player1_id = p1.id 
                             JOIN players p2 ON m.player2_id = p2.id 
                             WHERE m.tournament_id = ? AND m.result = 'pending' ''',
                          (tournament_id,))
                pairs = c.fetchall()
            discipline_pairs[discipline_name] = pairs

    return render_template('index.html', disciplines=disciplines, discipline_pairs=discipline_pairs)


# Регистрация игрока
@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name = request.form['name'].strip()
        disciplines = request.form.getlist('disciplines')
        if not name or not disciplines:
            flash('Введите имя и выберите хотя бы одну дисциплину.', 'error')
            return redirect(url_for('register'))

        with sqlite3.connect('tournament.db') as conn:
            c = conn.cursor()
            try:
                c.execute('INSERT INTO players (name) VALUES (?)', (name,))
                player_id = c.lastrowid
                for d_id in disciplines:
                    c.execute('INSERT INTO registrations (player_id, discipline_id) VALUES (?, ?)', (player_id, d_id))
                conn.commit()
                flash('Игрок успешно зарегистрирован!', 'success')
                return redirect(url_for('index'))
            except sqlite3.IntegrityError:
                flash('Имя уже занято.', 'error')
                return redirect(url_for('register'))

    with sqlite3.connect('tournament.db') as conn:
        c = conn.cursor()
        c.execute('SELECT id, name FROM disciplines')
        disciplines = c.fetchall()
    return render_template('register.html', disciplines=disciplines)


# Страница дисциплины
@app.route('/discipline/<int:discipline_id>')
def discipline(discipline_id):
    with sqlite3.connect('tournament.db') as conn:
        c = conn.cursor()
        c.execute('SELECT name FROM disciplines WHERE id = ?', (discipline_id,))
        discipline_name = c.fetchone()[0]

        if discipline_name in ['Покер', 'Дартс']:
            c.execute('''SELECT p.name, COALESCE(s.points, 0) as points
                         FROM players p
                         JOIN registrations r ON p.id = r.player_id
                         LEFT JOIN standings s ON p.id = s.player_id AND s.discipline_id = ?
                         WHERE r.discipline_id = ?
                         ORDER BY s.points DESC NULLS LAST''', (discipline_id, discipline_id))
            standings = c.fetchall()
        else:
            if discipline_id == 6:
                c.execute('''SELECT p.name, COALESCE(s.games, 0) as games, COALESCE(s.wins, 0) as wins, 
                             COALESCE(s.losses, 0) as losses, COALESCE(s.draws, 0) as draws, COALESCE(s.points, 0) as points
                             FROM players p
                             JOIN registrations r ON p.id = r.player_id
                             LEFT JOIN standings s ON p.id = s.player_id AND s.discipline_id = ?
                             WHERE r.discipline_id = ?
                             ORDER BY s.points DESC NULLS LAST''', (discipline_id, discipline_id))
            else:
                c.execute('''SELECT p.name, COALESCE(s.games, 0) as games, COALESCE(s.wins, 0) as wins, 
                             COALESCE(s.losses, 0) as losses, COALESCE(s.points, 0) as points
                             FROM players p
                             JOIN registrations r ON p.id = r.player_id
                             LEFT JOIN standings s ON p.id = s.player_id AND s.discipline_id = ?
                             WHERE r.discipline_id = ?
                             ORDER BY s.points DESC NULLS LAST''', (discipline_id, discipline_id))
            standings = c.fetchall()
    return render_template('discipline.html', standings=standings, discipline_name=discipline_name,
                           discipline_id=discipline_id)


# Страница игроков
@app.route('/players')
def players():
    with sqlite3.connect('tournament.db') as conn:
        c = conn.cursor()
        c.execute('SELECT id, name FROM players ORDER BY name')
        players = c.fetchall()
        c.execute('SELECT id, name FROM disciplines')
        disciplines = c.fetchall()
        # Получаем регистрации
        c.execute('SELECT player_id, discipline_id FROM registrations')
        registrations = c.fetchall()
        # Создаем словарь для удобного доступа
        player_disciplines = {player[0]: [] for player in players}
        for reg in registrations:
            player_disciplines[reg[0]].append(reg[1])
    return render_template('players.html', players=players, disciplines=disciplines,
                           player_disciplines=player_disciplines)


# Страница результатов жеребьевки (общая)
@app.route('/draw_results')
def draw_results():
    with sqlite3.connect('tournament.db') as conn:
        c = conn.cursor()
        c.execute('''SELECT t.id, d.name, t.date 
                     FROM tournaments t 
                     JOIN disciplines d ON t.discipline_id = d.id 
                     WHERE EXISTS (
                         SELECT 1 FROM matches m 
                         WHERE m.tournament_id = t.id AND m.result = 'pending'
                     )
                     ORDER BY t.date DESC''')
        tournaments = c.fetchall()
        tournament_pairs = []
        for tournament in tournaments:
            tournament_id, discipline_name, date = tournament
            c.execute('''SELECT p1.name, p2.name 
                         FROM matches m 
                         JOIN players p1 ON m.player1_id = p1.id 
                         JOIN players p2 ON m.player2_id = p2.id 
                         WHERE m.tournament_id = ? AND m.result = 'pending' ''',
                      (tournament_id,))
            pairs = c.fetchall()
            if pairs:
                tournament_pairs.append({
                    'tournament_id': tournament_id,
                    'discipline_name': discipline_name,
                    'date': date,
                    'pairs': pairs
                })
    return render_template('all_draw_results.html', tournament_pairs=tournament_pairs)


# Логин админки
@app.route('/admin/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        if username == 'admin' and password == 'ampg':
            session['admin'] = True
            flash('Вход выполнен успешно!', 'success')
            return redirect(url_for('admin'))
        flash('Неверный логин или пароль.', 'error')
    return render_template('login.html')


# Выход из админки
@app.route('/admin/logout')
def logout():
    session.pop('admin', None)
    flash('Вы вышли из админ-панели.', 'success')
    return redirect(url_for('index'))


# Админ-панель
@app.route('/admin')
@admin_required
def admin():
    with sqlite3.connect('tournament.db') as conn:
        c = conn.cursor()
        c.execute('SELECT id, name FROM disciplines')
        disciplines = c.fetchall()
        c.execute('''SELECT t.id, t.date, d.name 
                     FROM tournaments t 
                     JOIN disciplines d ON t.discipline_id = d.id 
                     ORDER BY t.date DESC''')
        tournaments = c.fetchall()
    return render_template('admin.html', disciplines=disciplines, tournaments=tournaments)


# Создание турнира (для покера и дартса)
@app.route('/admin/create_tournament/<int:discipline_id>', methods=['POST'])
@admin_required
def create_tournament(discipline_id):
    with sqlite3.connect('tournament.db') as conn:
        c = conn.cursor()
        c.execute('SELECT name FROM disciplines WHERE id = ?', (discipline_id,))
        discipline_name = c.fetchone()[0]
        if discipline_name not in ['Покер', 'Дартс']:
            flash('Создание турнира доступно только для покера и дартса.', 'error')
            return redirect(url_for('admin'))

        c.execute('SELECT player_id FROM registrations WHERE discipline_id = ?', (discipline_id,))
        players = c.fetchall()
        if len(players) < 2:
            flash('Недостаточно игроков для создания турнира.', 'error')
            return redirect(url_for('admin'))

        c.execute('INSERT INTO tournaments (discipline_id, date) VALUES (?, ?)',
                  (discipline_id, datetime.now().strftime('%Y-%m-%d')))
        conn.commit()
        flash(f'Турнир по {discipline_name} успешно создан!', 'success')
    return redirect(url_for('admin'))


# Жеребьевка
@app.route('/admin/draw/<int:discipline_id>', methods=['POST'])
@admin_required
def draw(discipline_id):
    with sqlite3.connect('tournament.db') as conn:
        c = conn.cursor()
        c.execute('SELECT name FROM disciplines WHERE id = ?', (discipline_id,))
        discipline_name = c.fetchone()[0]
        if discipline_name in ['Покер', 'Дартс']:
            flash(f'Жеребьевка не требуется для {discipline_name}.', 'error')
            return redirect(url_for('admin'))

        c.execute('SELECT player_id FROM registrations WHERE discipline_id = ?', (discipline_id,))
        players = [row[0] for row in c.fetchall()]

        if len(players) < 2:
            flash('Недостаточно игроков для жеребьевки.', 'error')
            return redirect(url_for('admin'))

        c.execute('INSERT INTO tournaments (discipline_id, date) VALUES (?, ?)',
                  (discipline_id, datetime.now().strftime('%Y-%m-%d')))
        tournament_id = c.lastrowid

        # Создаем все возможные пары для кругового турнира
        pairs = list(combinations(players, 2))
        random.shuffle(pairs)

        for p1, p2 in pairs:
            c.execute('INSERT INTO matches (tournament_id, player1_id, player2_id, result) VALUES (?, ?, ?, ?)',
                      (tournament_id, p1, p2, 'pending'))
        conn.commit()
        flash('Жеребьевка проведена успешно!', 'success')
    return redirect(url_for('admin'))


# Просмотр результатов жеребьевки (админ)
@app.route('/admin/draw_results/<int:tournament_id>')
@admin_required
def admin_draw_results(tournament_id):
    with sqlite3.connect('tournament.db') as conn:
        c = conn.cursor()
        c.execute('SELECT d.name FROM tournaments t JOIN disciplines d ON t.discipline_id = d.id WHERE t.id = ?',
                  (tournament_id,))
        discipline_name = c.fetchone()[0]
        c.execute('''SELECT p1.name, p2.name 
                     FROM matches m 
                     JOIN players p1 ON m.player1_id = p1.id 
                     JOIN players p2 ON m.player2_id = p2.id 
                     WHERE m.tournament_id = ? AND m.result = 'pending' ''',
                  (tournament_id,))
        pairs = c.fetchall()
    return render_template('draw_results.html', tournament_id=tournament_id, discipline_name=discipline_name,
                           pairs=pairs)


# Внесение результатов
@app.route('/admin/results/<int:tournament_id>', methods=['GET', 'POST'])
@admin_required
def results(tournament_id):
    with sqlite3.connect('tournament.db') as conn:
        c = conn.cursor()
        c.execute('SELECT discipline_id FROM tournaments WHERE id = ?', (tournament_id,))
        discipline_id = c.fetchone()[0]
        c.execute('SELECT name FROM disciplines WHERE id = ?', (discipline_id,))
        discipline_name = c.fetchone()[0]

        if request.method == 'POST':
            if discipline_name in ['Дартс', 'Покер']:
                places = request.form.getlist('places')
                c.execute(
                    'SELECT p.id, p.name FROM players p JOIN registrations r ON p.id = r.player_id WHERE r.discipline_id = ?',
                    (discipline_id,))
                players = c.fetchall()
                if len(places) != len(players):
                    flash('Укажите места для всех игроков.', 'error')
                    return redirect(url_for('results', tournament_id=tournament_id))

                # Проверка уникальности мест (1-5)
                used_places = [int(p) for p in places if p]
                if len(used_places) != len(set(used_places)):
                    flash('Места должны быть уникальными.', 'error')
                    return redirect(url_for('results', tournament_id=tournament_id))

                points_map = {1: 5, 2: 4, 3: 3, 4: 2, 5: 1}
                for i, player in enumerate(players):
                    place = int(places[i]) if places[i] else 0
                    points = points_map.get(place, 0)
                    c.execute('INSERT INTO results (tournament_id, player_id, points, place) VALUES (?, ?, ?, ?)',
                              (tournament_id, player[0], points, place))
                    # Обновление standings
                    c.execute('SELECT points, games FROM standings WHERE player_id = ? AND discipline_id = ?',
                              (player[0], discipline_id))
                    row = c.fetchone()
                    if row:
                        c.execute(
                            'UPDATE standings SET points = ?, games = ? WHERE player_id = ? AND discipline_id = ?',
                            (row[0] + points, row[1] + 1, player[0], discipline_id))
                    else:
                        c.execute(
                            'INSERT INTO standings (player_id, discipline_id, games, points, wins, losses, draws) VALUES (?, ?, ?, ?, ?, ?, ?)',
                            (player[0], discipline_id, 1, points, 0, 0, 0))
            else:
                matches = request.form.getlist('results')
                c.execute('SELECT id, player1_id, player2_id FROM matches WHERE tournament_id = ? AND result = ?',
                          (tournament_id, 'pending'))
                pending = c.fetchall()
                if len(matches) != len(pending):
                    flash('Укажите результаты для всех матчей.', 'error')
                    return redirect(url_for('results', tournament_id=tournament_id))

                for i, match in enumerate(pending):
                    match_id, p1, p2 = match
                    result = matches[i]
                    points_p1, points_p2 = 0, 0
                    wins_p1, losses_p1, draws_p1 = 0, 0, 0
                    wins_p2, losses_p2, draws_p2 = 0, 0, 0

                    if discipline_name == 'Нарды' and result == 'mars':
                        wins_p1 = 1
                        losses_p2 = 1
                        points_p1 = 3  # 3 очка за марс
                    elif discipline_name == 'Нарды' and result == 'mars_p2':
                        wins_p2 = 1
                        losses_p1 = 1
                        points_p2 = 3
                    elif result == 'p1':
                        wins_p1 = 1
                        losses_p2 = 1
                        points_p1 = 1 if discipline_id != 6 else 3  # 3 очка за победу в FIFA, 1 в остальных
                    elif result == 'p2':
                        wins_p2 = 1
                        losses_p1 = 1
                        points_p2 = 1 if discipline_id != 6 else 3  # 3 очка за победу в FIFA, 1 в остальных
                    elif result == 'draw' and discipline_id == 6:
                        draws_p1 = draws_p2 = 1
                        points_p1 = 1
                        points_p2 = 1

                    print(f"Match {match_id}: p1={points_p1}, p2={points_p2}, result={result}")

                    c.execute('UPDATE matches SET result = ?, points_player1 = ?, points_player2 = ? WHERE id = ?',
                              (result, points_p1, points_p2, match_id))

                    for player_id, points, wins, losses, draws in [(p1, points_p1, wins_p1, losses_p1, draws_p1),
                                                                   (p2, points_p2, wins_p2, losses_p2, draws_p2)]:
                        if player_id:
                            c.execute(
                                'SELECT points, games, wins, losses, draws FROM standings WHERE player_id = ? AND discipline_id = ?',
                                (player_id, discipline_id))
                            row = c.fetchone()
                            if row:
                                c.execute(
                                    'UPDATE standings SET points = ?, games = ?, wins = ?, losses = ?, draws = ? WHERE player_id = ? AND discipline_id = ?',
                                    (row[0] + points, row[1] + 1, row[2] + wins, row[3] + losses, row[4] + draws,
                                     player_id, discipline_id))
                            else:
                                c.execute(
                                    'INSERT INTO standings (player_id, discipline_id, games, points, wins, losses, draws) VALUES (?, ?, ?, ?, ?, ?, ?)',
                                    (player_id, discipline_id, 1, points, wins, losses, draws))
            conn.commit()
            flash('Результаты внесены успешно!', 'success')
            return redirect(url_for('admin'))

        c.execute('SELECT id, player1_id, player2_id, result FROM matches WHERE tournament_id = ?', (tournament_id,))
        matches = c.fetchall()
        c.execute(
            'SELECT p.id, p.name FROM players p JOIN registrations r ON p.id = r.player_id WHERE r.discipline_id = ?',
            (discipline_id,))
        players = c.fetchall()
    return render_template('results.html', tournament_id=tournament_id, discipline_name=discipline_name,
                           matches=matches, players=players)


# Экспорт в CSV
@app.route('/export/<int:discipline_id>')
def export(discipline_id):
    with sqlite3.connect('tournament.db') as conn:
        c = conn.cursor()
        c.execute('SELECT name FROM disciplines WHERE id = ?', (discipline_id,))
        discipline_name = c.fetchone()[0]

        output = io.StringIO()
        writer = csv.writer(output)

        if discipline_name in ['Покер', 'Дартс']:
            writer.writerow(['Имя', 'Очки'])
            c.execute('''SELECT p.name, COALESCE(s.points, 0) as points
                         FROM players p
                         JOIN registrations r ON p.id = r.player_id
                         LEFT JOIN standings s ON p.id = s.player_id AND s.discipline_id = ?
                         WHERE r.discipline_id = ?
                         ORDER BY s.points DESC NULLS LAST''', (discipline_id, discipline_id))
            for row in c.fetchall():
                writer.writerow(row)
        else:
            if discipline_id == 6:
                writer.writerow(['Имя', 'Игры', 'Победы', 'Поражения', 'Ничьи', 'Очки'])
            else:
                writer.writerow(['Имя', 'Игры', 'Победы', 'Поражения', 'Очки'])
            if discipline_id == 6:
                c.execute('''SELECT p.name, COALESCE(s.games, 0) as games, COALESCE(s.wins, 0) as wins, 
                             COALESCE(s.losses, 0) as losses, COALESCE(s.draws, 0) as draws, COALESCE(s.points, 0) as points
                             FROM players p
                             JOIN registrations r ON p.id = r.player_id
                             LEFT JOIN standings s ON p.id = s.player_id AND s.discipline_id = ?
                             WHERE r.discipline_id = ?
                             ORDER BY s.points DESC NULLS LAST''', (discipline_id, discipline_id))
            else:
                c.execute('''SELECT p.name, COALESCE(s.games, 0) as games, COALESCE(s.wins, 0) as wins, 
                             COALESCE(s.losses, 0) as losses, COALESCE(s.points, 0) as points
                             FROM players p
                             JOIN registrations r ON p.id = r.player_id
                             LEFT JOIN standings s ON p.id = s.player_id AND s.discipline_id = ?
                             WHERE r.discipline_id = ?
                             ORDER BY s.points DESC NULLS LAST''', (discipline_id, discipline_id))
            for row in c.fetchall():
                writer.writerow(row)

        output.seek(0)
        return send_file(output, mimetype='text/csv', as_attachment=True, download_name=f'{discipline_name}.csv')


if __name__ == '__main__':
    init_db()
    app.run(host='0.0.0.0', port=5100, debug=True)

