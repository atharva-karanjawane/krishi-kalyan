from flask import Flask, request, jsonify, session, render_template, redirect, url_for, flash
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
import sqlite3
from database import get_db_connection, init_db, get_farm_data
from models.rap_filter import RAPFilterModel
from models.impact_predictor import ImpactPredictor

app = Flask(__name__)
app.config['SECRET_KEY'] = '20051947'
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

class User(UserMixin):
    def __init__(self, id, username, email):
        self.id = id
        self.username = username
        self.email = email

@login_manager.user_loader
def load_user(user_id):
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT * FROM users WHERE user_id = ?', (user_id,))
            user_data = cursor.fetchone()
            if user_data:
                return User(user_data['user_id'], user_data['username'], user_data['email'])
            return None
    except Exception as e:
        print(f"Error loading user: {str(e)}")
        return None

@app.route('/')
def index():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'GET':
        return render_template('register.html')

    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        password = request.form.get('password')

        try:
            with get_db_connection() as conn:
                cursor = conn.cursor()
                password_hash = generate_password_hash(password)
                cursor.execute(
                    'INSERT INTO users (username, email, password_hash) VALUES (?, ?, ?)',
                    (username, email, password_hash)
                )
                flash('Registration successful! Please login.', 'success')
                return redirect(url_for('login'))
        except sqlite3.IntegrityError:
            flash('Username or email already exists!', 'error')
            return redirect(url_for('register'))
        except Exception as e:
            flash(f'Error during registration: {str(e)}', 'error')
            return redirect(url_for('register'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'GET':
        return render_template('login.html')

    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')

        try:
            with get_db_connection() as conn:
                cursor = conn.cursor()
                cursor.execute('SELECT * FROM users WHERE username = ?', (username,))
                user_data = cursor.fetchone()

                if user_data and check_password_hash(user_data['password_hash'], password):
                    user = User(user_data['user_id'], user_data['username'], user_data['email'])
                    login_user(user)
                    flash('Logged in successfully!', 'success')
                    return redirect(url_for('dashboard'))

                flash('Invalid username or password!', 'error')
                return redirect(url_for('login'))
        except Exception as e:
            flash(f'Error during login: {str(e)}', 'error')
            return redirect(url_for('login'))

@app.route('/dashboard')
@login_required
def dashboard():
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT * FROM farm_details WHERE user_id = ?', (current_user.id,))
            farms = cursor.fetchall()

            farm_data = []
            for farm in farms:
                cursor.execute('''
                    SELECT * FROM farm_sensor_data
                    WHERE farm_id = ?
                    ORDER BY timestamp DESC
                    LIMIT 1
                ''', (farm['farm_id'],))
                sensor_data = cursor.fetchone()
                farm_data.append({
                    'farm': dict(farm),
                    'sensor_data': dict(sensor_data) if sensor_data else None
                })

            return render_template('dashboard.html', farm_data=farm_data)
    except Exception as e:
        flash(f'Error loading dashboard: {str(e)}', 'error')
        return redirect(url_for('index'))

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))

@app.route('/farm/add', methods=['POST'])
@login_required
def add_farm():
    farm_name = request.form.get('farm_name')
    width = request.form.get('width')
    length = request.form.get('length')
    soil_type = request.form.get('soil_type')
    last_harvest_crop = request.form.get('last_harvest_crop')
    last_harvest_date = request.form.get('last_harvest_date')

    if not all([farm_name, width, length, soil_type]):
        flash('Farm name, width, length, and soil type are required!', 'error')
        return redirect(url_for('dashboard'))

    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            total_area = float(width) * float(length)
            cursor.execute('''
                INSERT INTO farm_details
                (user_id, farm_name, width, length, total_area, soil_type,
                 last_harvest_crop, last_harvest_date)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ''', (current_user.id, farm_name, width, length, total_area,
                  soil_type, last_harvest_crop, last_harvest_date))
            flash('Farm added successfully!', 'success')
    except Exception as e:
        flash(f'Error adding farm: {str(e)}', 'error')

    return redirect(url_for('dashboard'))

@app.route('/farm/list', methods=['GET'])
@login_required
def list_farms():
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT * FROM farm_details WHERE user_id = ?', (current_user.id,))
            farms = cursor.fetchall()
            return jsonify([dict(farm) for farm in farms])
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/sensor/log', methods=['POST'])
@login_required
def log_sensor_data():
    data = request.get_json()
    required_fields = ['farm_id', 'nitrogen', 'phosphorus', 'potassium',
                      'humidity', 'soil_conductivity', 'temperature']

    if not all(key in data for key in required_fields):
        return jsonify({'error': 'Missing required fields'}), 400

    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO farm_sensor_data
                (farm_id, nitrogen, phosphorus, potassium, humidity,
                 soil_conductivity, temperature, weather_description)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ''', (data['farm_id'], data['nitrogen'], data['phosphorus'],
                  data['potassium'], data['humidity'], data['soil_conductivity'],
                  data['temperature'], data.get('weather_description')))
            return jsonify({'message': 'Sensor data logged successfully'}), 201
    except Exception as e:
        return jsonify({'error': str(e)}), 400

@app.route('/analyze_raps/<int:farm_id>', methods=['GET'])
@login_required
def analyze_raps(farm_id):
    try:
        farm = get_farm_data(farm_id)
        if not farm or farm['user_id'] != current_user.id:
            flash('Farm not found or access denied', 'error')
            return redirect(url_for('dashboard'))

        print(f"Analyzing RAPs for farm {farm_id}")
        model = RAPFilterModel()
        results = model.analyze_farm(farm_id)

        if results is None:
            flash('Unable to analyze RAPs. Please check farm data.', 'error')
            return redirect(url_for('dashboard'))

        print(f"Analysis complete. Found {len(results)} recommendations")
        return render_template(
            'rap_analysis.html',
            results=results,
            farm_id=farm_id,
            farm_name=farm['farm_name']
        )
    except Exception as e:
        print(f"Error in analyze_raps route: {str(e)}")
        flash(f'Error analyzing RAPs: {str(e)}', 'error')
        return redirect(url_for('dashboard'))
    
@app.route('/analyze_impact/<int:farm_id>/<int:rap_id>', methods=['GET'])
@login_required
def analyze_impact(farm_id, rap_id):
    try:
        # Verify farm ownership
        farm = get_farm_data(farm_id)
        if not farm or farm['user_id'] != current_user.id:
            flash('Farm not found or access denied', 'error')
            return redirect(url_for('dashboard'))

        # Initialize predictor
        predictor = ImpactPredictor()

        # Get predictions
        env_impact = predictor.predict_environmental_impact(farm_id, rap_id)
        eco_impact = predictor.predict_economic_impact(farm_id, rap_id)

        if env_impact is None or eco_impact is None:
            flash('Error generating impact predictions', 'error')
            return redirect(url_for('dashboard'))

        # Get RAP details
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT * FROM rap_catalog WHERE rap_id = ?', (rap_id,))
            rap_data = dict(cursor.fetchone())

        return render_template(
            'impact_analysis.html',
            farm=farm,
            farm_id=farm_id,
            rap=rap_data,
            environmental_impact=env_impact,
            economic_impact=eco_impact
        )

    except Exception as e:
        print(f"Error in impact analysis: {str(e)}")
        flash('Error analyzing impact', 'error')
        return redirect(url_for('dashboard'))

if __name__ == '__main__':
    init_db()
    app.run(debug=True)