import os
from flask import Flask, request, jsonify, session, render_template, redirect, url_for, flash, jsonify
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
import requests
from werkzeug.security import generate_password_hash, check_password_hash
import sqlite3
from database import get_db_connection, get_db_connection2, init_db, get_farm_data, save_rap_analysis, DB_FILE
from models.rap_filter import RAPFilterModel
from models.impact_predictor import ImpactPredictor
import json
import threading
import serial
import time
from datetime import datetime

# current_time = datetime.now()

from financial_analysis import SimplifiedFinancialAnalyzer

app = Flask(__name__)
app.config['SECRET_KEY'] = '20051947'
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

DB_NAME = DB_FILE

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
    return render_template('index.html')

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
            cursor.execute('SELECT * FROM users WHERE user_id = ?', (current_user.id,))
            user_data = cursor.fetchone()
            
            # Get farm data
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
                
                # Get last updated date
                cursor.execute('''
                    SELECT MAX(timestamp) as last_updated 
                    FROM farm_sensor_data 
                    WHERE farm_id = ?
                ''', (farm['farm_id'],))
                last_updated = cursor.fetchone()['last_updated']
                
                farm_data.append({
                    'farm': dict(farm),
                    'sensor_data': dict(sensor_data) if sensor_data else None,
                    'last_updated': last_updated
                })

            return render_template(
                'dashboard.html',
                user={
                    'name': user_data['username'],
                    'email': user_data['email']
                },
                farm_data=farm_data,
                # current_date=datetime.now().strftime('%Y-%m-%d')
            )
            
    except Exception as e:
        flash(f'Error loading dashboard: {str(e)}', 'error')
        return redirect(url_for('index'))

@app.route('/weather', methods=['GET'])
def get_weather():
    lat = request.args.get('lat')
    lon = request.args.get('lon')

    if not lat or not lon:
        return jsonify({"error": "Latitude and longitude are required"}), 400

    try:
        weather_api_url = f"https://api.openweathermap.org/data/2.5/weather?lat={lat}&lon={lon}&appid=7ee802738c183066bcd45694bab60c5b&units=metric"
        response = requests.get(weather_api_url)
        data = response.json()

        if response.status_code != 200:
            return jsonify({"error": data.get("message", "Failed to fetch weather data")}), response.status_code

        weather_info = {
            "temperature": data["main"]["temp"],
            "humidity": data["main"]["humidity"],
            "wind_speed": data["wind"]["speed"],
            "location": data["name"]
        }

        return jsonify(weather_info)

    except Exception as e:
        return jsonify({"error": str(e)}), 500
    
@app.route('/get_policy')
@login_required
def get_policy():
    try:
        file_path = os.path.join(os.path.dirname(__file__), "schemes.json")
        with open(file_path, 'r', encoding='utf-8') as file:
            data = json.load(file)
        return jsonify(data)
    except json.JSONDecodeError:
        return jsonify({"error": "Invalid JSON format"}), 500
    except Exception as e:
        return jsonify({"error": "Failed to load data", "message": str(e)}), 500
    
@app.route('/policy')
@login_required
def policy():
    return render_template('policy.html')


@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('index'))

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

@app.route('/start_analysis/<int:farm_id>', methods=['GET'])
@login_required
def start_analysis(farm_id):
    try:
        # Verify farm ownership
        farm = get_farm_data(farm_id)
        if not farm or farm['user_id'] != current_user.id:
            flash('Farm not found or access denied', 'error')
            return redirect(url_for('dashboard'))
            
        return render_template('analysis_loading.html', 
                             farm_id=farm_id,
                             farm_name=farm['farm_name'])
    except Exception as e:
        flash(f'Error starting analysis: {str(e)}', 'error')
        return redirect(url_for('dashboard'))

@app.route('/perform_analysis/<int:farm_id>', methods=['GET'])  # Changed to GET
@login_required
def perform_analysis(farm_id):
    try:
        # Verify farm ownership
        farm = get_farm_data(farm_id)
        if not farm or farm['user_id'] != current_user.id:
            return jsonify({'status': 'error', 'message': 'Farm not found or access denied'})

        # Initialize models
        rap_filter = RAPFilterModel()
        impact_predictor = ImpactPredictor()

        # 1. Get filtered RAPs
        filtered_raps = rap_filter.analyze_farm(farm_id)
        if not filtered_raps:
            return jsonify({'status': 'error', 'message': 'No suitable RAPs found'})

        # 2. Calculate impacts for each filtered RAP
        comprehensive_results = []
        
        for rap in filtered_raps:
            # Get environmental and economic impacts
            env_impact = impact_predictor.predict_environmental_impact(farm_id, rap['rap_id'])
            eco_impact = impact_predictor.predict_economic_impact(farm_id, rap['rap_id'])

            # Calculate overall scores
            environmental_score = (
                env_impact['soil_health_score'] * 0.3 +
                env_impact['carbon_reduction_tons'] * 0.2 +
                env_impact['water_saved_liters'] * 0.2 +
                env_impact['biodiversity_impact'] * 0.15 +
                env_impact['erosion_prevention'] * 0.15
            ) if env_impact else 0

            economic_score = (
                eco_impact['roi_percentage'] * 0.4 +
                eco_impact['expected_yield_increase'] * 0.3 +
                (1 / eco_impact['payback_period_months']) * 100 * 0.3
            ) if eco_impact else 0

            # Combine all scores
            overall_score = (
                rap['compatibility_score'] * 0.4 +
                environmental_score * 0.3 +
                economic_score * 0.3
            )

            comprehensive_results.append({
                'rap_id': rap['rap_id'],
                'name': rap['name'],
                'description': rap['description'],
                'compatibility_score': float(rap['compatibility_score']),
                'environmental_impact': env_impact,
                'economic_impact': eco_impact,
                'overall_score': float(overall_score),
                'recommendations': rap.get('recommendations', [])
            })

        # Sort by overall score and get top 3
        comprehensive_results.sort(key=lambda x: x['overall_score'], reverse=True)
        top_recommendations = comprehensive_results[:3]

        return jsonify({
            'status': 'success',
            'recommendations': top_recommendations
        })

    except Exception as e:
        print(f"Error in comprehensive analysis: {str(e)}")
        return jsonify({'status': 'error', 'message': str(e)})

@app.route('/view', methods=['GET'])
def view_data():
    try:
        # Get the last 20 readings from the database
        conn = sqlite3.connect(DB_NAME)
        conn.row_factory = sqlite3.Row  # This enables column access by name
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM SensorReadings
            ORDER BY timestamp DESC
            LIMIT 20
        """)
        rows = cursor.fetchall()
        conn.close()

        # Convert to HTML table
        table_rows = ""
        for row in rows:
            table_rows += f"""
            <tr>
                <td>{row['timestamp']}</td>
                <td>{row['moisture']:.2f}</td>
                <td>{row['conductivity']:.2f}</td>
                <td>{row['nitrogen']:.2f}</td>
                <td>{row['phosphorus']:.2f}</td>
                <td>{row['potassium']:.2f}</td>
            </tr>
            """

        return f"""
        <html>
            <head>
                <title>Soil Sensor Data</title>
                <meta name="viewport" content="width=device-width, initial-scale=1">
                <style>
                    body {{ font-family: Arial, sans-serif; margin: 0; padding: 0; }}
                    .container {{ max-width: 1200px; margin: 0 auto; padding: 20px; }}
                    h1 {{ color: #4CAF50; }}
                    table {{ border-collapse: collapse; width: 100%; }}
                    th, td {{ text-align: left; padding: 12px 8px; }}
                    tr:nth-child(even) {{ background-color: #f2f2f2; }}
                    th {{ background-color: #4CAF50; color: white; }}
                    .back {{ margin-top: 20px; }}
                    .back a {{ color: #4CAF50; text-decoration: none; display: inline-block; padding: 10px 15px; }}
                    .back a:hover {{ text-decoration: underline; }}
                    @media (max-width: 768px) {{
                        table {{ display: block; overflow-x: auto; }}
                    }}
                </style>
            </head>
            <body>
                <div class="container">
                    <h1>Recent Soil Sensor Readings</h1>
                    <table>
                        <tr>
                            <th>Timestamp</th>
                            <th>Moisture (%)</th>
                            <th>Conductivity (µS/cm)</th>
                            <th>Nitrogen</th>
                            <th>Phosphorus</th>
                            <th>Potassium</th>
                        </tr>
                        {table_rows}
                    </table>
                    <div class="back">
                        <a href="/">← Back to Home</a>
                    </div>
                </div>
                <script>
                    // Auto-refresh every 60 seconds
                    setTimeout(function() {{
                        location.reload();
                    }}, 60000);
                </script>
            </body>
        </html>
        """
    except Exception as e:
        return f"Error retrieving data: {e}"
    

@app.route('/water_budget/<int:farm_id>', methods=['GET', 'POST'])
@login_required
def water_budget(farm_id):
    try:
        # Verify farm ownership
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT * FROM farm_details
                WHERE farm_id = ? AND user_id = ?
            ''', (farm_id, current_user.id))
            farm = cursor.fetchone()

            if not farm:
                flash('Farm not found or access denied', 'error')
                return redirect(url_for('dashboard'))

        if request.method == 'POST':
            # Get user inputs
            water_data = {
                'annual_rainfall': float(request.form.get('annual_rainfall', 0)),
                'runoff_percentage': float(request.form.get('runoff_percentage', 0)),
                'current_groundwater': float(request.form.get('current_groundwater', 0)),
                'max_groundwater': float(request.form.get('max_groundwater', 0)),
                'soil_moisture': float(request.form.get('soil_moisture', 0))
            }

            analyzer = WaterBudgetAnalyzer()
            results = analyzer.analyze_water_budget(farm, water_data)

            return render_template(
                'water_budget_results.html',
                results=results,
                farm=farm
            )

        # GET request - show the form
        return render_template(
            'water_budget_form.html',
            farm=farm
        )

    except Exception as e:
        flash(f'Error: {str(e)}', 'error')
        return redirect(url_for('dashboard'))

class WaterBudgetAnalyzer:
    def __init__(self):
        # Crop water requirements in mm per growing season
        self.crop_water_requirements = {
            'rice': 1200,
            'wheat': 450,
            'maize': 500,
            'cotton': 700,
            'sugarcane': 1500,
            'pulses': 350,
            'vegetables': 400,
            'oilseeds': 400
        }

        # Drought resistance scores (1-10)
        self.drought_resistance = {
            'rice': 3,
            'wheat': 5,
            'maize': 6,
            'cotton': 7,
            'sugarcane': 4,
            'pulses': 8,
            'vegetables': 5,
            'oilseeds': 7
        }

    def analyze_water_budget(self, farm, water_data):
        """Analyze water budget and recommend crops"""
        try:
            # Calculate area in hectares
            area_hectares = farm['total_area'] / 10000

            # Calculate water budget components
            total_rainfall = water_data['annual_rainfall'] * area_hectares * 10  # Convert mm to m³
            runoff = total_rainfall * (water_data['runoff_percentage'] / 100)
            effective_rainfall = total_rainfall - runoff

            available_groundwater = water_data['current_groundwater'] * 1000  # Convert to m³
            max_groundwater = water_data['max_groundwater'] * 1000
            soil_moisture = water_data['soil_moisture'] * area_hectares * 10

            total_water = effective_rainfall + available_groundwater + soil_moisture

            # Calculate water budget score
            water_score = self._calculate_water_score(
                total_water,
                max_groundwater,
                water_data['runoff_percentage'],
                available_groundwater
            )

            # Get crop recommendations
            recommendations = self._get_crop_recommendations(
                total_water,
                area_hectares,
                farm['soil_type']
            )

            # Generate insights
            insights = self._generate_insights(
                water_score,
                water_data,
                recommendations
            )

            return {
                'water_budget': {
                    'total_water_available': round(total_water, 2),
                    'effective_rainfall': round(effective_rainfall, 2),
                    'available_groundwater': round(available_groundwater, 2),
                    'soil_moisture': round(soil_moisture, 2),
                    'runoff': round(runoff, 2)
                },
                'water_score': water_score,
                'recommendations': recommendations,
                'insights': insights
            }

        except Exception as e:
            print(f"Error in water budget analysis: {e}")
            return None

    def _calculate_water_score(self, total_water, max_groundwater, runoff_percentage, available_groundwater):
        """Calculate water budget score out of 100"""
        # Water availability score (0-40)
        water_availability = min(40, (total_water / max_groundwater) * 40)

        # Runoff score (0-30) - Lower runoff is better
        runoff_score = max(0, 30 - (runoff_percentage / 100) * 30)

        # Groundwater sustainability score (0-30)
        groundwater_score = min(30, (available_groundwater / max_groundwater) * 30)

        return round(water_availability + runoff_score + groundwater_score, 2)

    def _get_crop_recommendations(self, total_water, area_hectares, soil_type):
        """Get crop recommendations based on water availability"""
        recommendations = []

        for crop, requirement in self.crop_water_requirements.items():
            water_needed = requirement * area_hectares
            if water_needed <= total_water:
                suitability_score = self._calculate_crop_suitability(
                    crop,
                    water_needed,
                    total_water,
                    soil_type
                )

                recommendations.append({
                    'crop': crop,
                    'water_requirement': round(water_needed, 2),
                    'suitability_score': suitability_score,
                    'drought_resistance': self.drought_resistance[crop]
                })

        # Sort by suitability score
        recommendations.sort(key=lambda x: x['suitability_score'], reverse=True)
        return recommendations[:3]  # Return top 3 recommendations

    def _calculate_crop_suitability(self, crop, water_needed, water_available, soil_type):
        """Calculate crop suitability score (0-100)"""
        # Water availability score (0-50)
        water_score = min(50, (water_available / water_needed) * 40)

        # Drought resistance score (0-30)
        drought_score = (self.drought_resistance[crop] / 10) * 30

        # Soil suitability score (0-20)
        soil_scores = {
            'rice': {'clay': 20, 'loamy': 15, 'sandy': 5, 'silt': 10},
            'wheat': {'clay': 15, 'loamy': 20, 'sandy': 10, 'silt': 15},
            'maize': {'clay': 10, 'loamy': 20, 'sandy': 15, 'silt': 15},
            'cotton': {'clay': 15, 'loamy': 20, 'sandy': 10, 'silt': 15},
            'sugarcane': {'clay': 15, 'loamy': 20, 'sandy': 5, 'silt': 15},
            'pulses': {'clay': 10, 'loamy': 20, 'sandy': 15, 'silt': 15},
            'vegetables': {'clay': 10, 'loamy': 20, 'sandy': 15, 'silt': 15},
            'oilseeds': {'clay': 15, 'loamy': 20, 'sandy': 10, 'silt': 15}
        }

        soil_score = soil_scores[crop].get(soil_type.lower(), 10)

        return round(water_score + drought_score + soil_score, 2)

    def _generate_insights(self, water_score, water_data, recommendations):
        """Generate insights based on analysis"""
        insights = []

        # Water availability insights
        if water_score >= 80:
            insights.append({
                'type': 'success',
                'message': 'Excellent water availability for sustainable farming'
            })
        elif water_score >= 60:
            insights.append({
                'type': 'info',
                'message': 'Good water availability, but consider water conservation measures'
            })
        else:
            insights.append({
                'type': 'warning',
                'message': 'Limited water availability. Consider drought-resistant crops'
            })

        # Runoff insights
        if water_data['runoff_percentage'] > 30:
            insights.append({
                'type': 'warning',
                'message': 'High runoff detected. Consider implementing water harvesting structures'
            })

        # Groundwater insights
        if water_data['current_groundwater'] < water_data['max_groundwater'] * 0.3:
            insights.append({
                'type': 'danger',
                'message': 'Low groundwater levels. Implement groundwater conservation measures'
            })

        # Crop recommendations
        if recommendations:
            insights.append({
                'type': 'success',
                'message': f"Best crop option: {recommendations[0]['crop'].title()} "
                          f"(Suitability Score: {recommendations[0]['suitability_score']})"
            })

        return insights
        
@app.route('/simple_financial_analysis/<int:farm_id>', methods=['GET', 'POST'])
@login_required
def simple_financial_analysis(farm_id):
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT * FROM farm_details
                WHERE farm_id = ? AND user_id = ?
            ''', (farm_id, current_user.id))
            farm = cursor.fetchone()

            if not farm:
                flash('Farm not found or access denied', 'error')
                return redirect(url_for('dashboard'))

        if request.method == 'POST':
            inputs = {
                'equipment_selected': request.form.getlist('equipment'),
                'crop_type': request.form.get('crop_type'),
                'current_yield': float(request.form.get('current_yield', 0)),
                'market_price': float(request.form.get('market_price', 0))
            }

            analyzer = SimplifiedFinancialAnalyzer()
            results = analyzer.analyze_financials(farm, inputs)

            return render_template(
                'simple_financial_results.html',
                results=results,
                farm=farm
            )

        return render_template(
            'simple_financial_form.html',
            farm=farm
        )

    except Exception as e:
        flash(f'Error: {str(e)}', 'error')
        return redirect(url_for('dashboard'))


# Arduino configuration
SERIAL_PORT = 'COM4'  # Your Arduino port
BAUD_RATE = 115200

# Initialize database
def init_db2():
    conn = sqlite3.connect('soil_data.db')
    conn.execute('''
    CREATE TABLE IF NOT EXISTS readings (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        timestamp TEXT,
        moisture REAL,
        conductivity REAL,
        nitrogen REAL,
        phosphorus REAL,
        potassium REAL
    )
    ''')
    conn.commit()
    conn.close()

# Read data from Arduino
def read_arduino_data():
    try:
        ser = serial.Serial(SERIAL_PORT, BAUD_RATE, timeout=1)
        print(f"Connected to Arduino on {SERIAL_PORT}")
        time.sleep(2)  # Allow connection to establish

        while True:
            if ser.in_waiting:
                line = ser.readline().decode('utf-8').strip()
                values = line.split(',')

                if len(values) == 5:
                    try:
                        moisture, conductivity, n, p, k = map(float, values)

                        # Save to database
                        conn = sqlite3.connect('soil_data.db')
                        conn.execute(
                            "INSERT INTO readings (timestamp, moisture, conductivity, nitrogen, phosphorus, potassium) VALUES (?, ?, ?, ?, ?, ?)",
                            (datetime.now().strftime('%Y-%m-%d %H:%M:%S'), moisture, conductivity, n, p, k)
                        )
                        conn.commit()
                        conn.close()
                        # print(f"Saved: M={moisture}, C={conductivity}, N={n}, P={p}, K={k}")
                    except Exception as e:
                        print(e)
            time.sleep(0.5)
    except Exception as e:
        print(f"Error: {e}")

@app.route('/data')
def get_data():
    try:
        conn = sqlite3.connect('soil_data.db')
        conn.row_factory = sqlite3.Row

        # Get latest reading
        latest = conn.execute("SELECT * FROM readings ORDER BY id DESC LIMIT 1").fetchone()

        # Get recent history
        history = conn.execute("SELECT * FROM readings ORDER BY id DESC LIMIT 10").fetchall()

        conn.close()

        if latest:
            return jsonify({
                'latest': dict(latest),
                'history': [dict(row) for row in history]
            })
        
        return jsonify({'latest': None, 'history': []})
    except Exception as e:
        print(f"Error: {e}")
        return jsonify({'error': str(e)})


import io
from flask import Flask, send_file, jsonify
from flask_login import login_required
from datetime import datetime
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Table, TableStyle, Spacer
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet

@app.route('/generate_report/<int:farm_id>', methods=['GET'])
@login_required
def generate_report(farm_id):
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()

            # Fetch farm details
            cursor.execute("SELECT farm_name, total_area, soil_type, last_harvest_crop FROM farm_details WHERE farm_id = ?", (farm_id,))
            farm = cursor.fetchone()
            if not farm:
                return jsonify({"error": "Farm not found"}), 404

            farm_data = {
                "Farm Name": farm[0],
                "Farm Area": f"{farm[1]} acres",
                "Soil Type": farm[2],
                "Last Harvest Crop": farm[3]
            }

        with get_db_connection2() as conn:
            cursor = conn.cursor()

            # Fetch sensor data
            cursor.execute("SELECT nitrogen, phosphorus, potassium, moisture, conductivity FROM readings ORDER BY timestamp DESC LIMIT 1")
            sensor = cursor.fetchone()

            soil_data = [
                ['Parameter', 'Value'],
                ['Nitrogen', f'{sensor[0]} ppm' if sensor else 'N/A'],
                ['Phosphorus', f'{sensor[1]} ppm' if sensor else 'N/A'],
                ['Potassium', f'{sensor[2]} ppm' if sensor else 'N/A'],
                ['Humidity', f'{sensor[3]}%' if sensor else 'N/A'],
                ['Soil Conductivity', f'{sensor[4]} dS/m' if sensor else 'N/A']
            ]

            # Fetch economic impact (Disabled in your code)
            economic = None

            financial_data = [
                ['Category', 'Amount (₹)'],
                ['Initial Cost', f'{economic[0]:,.2f}' if economic else 'N/A'],
                ['Expected Yield Increase', f'{economic[1]:,.2f}%' if economic else 'N/A'],
                ['Projected Profit', f'{economic[2]:,.2f}' if economic else 'N/A']
            ]

        # Create an in-memory buffer
        pdf_buffer = io.BytesIO()
        doc = SimpleDocTemplate(pdf_buffer, pagesize=letter)
        styles = getSampleStyleSheet()
        elements = []

        # Title & Date
        elements.append(Paragraph("Farm Analysis Report", styles['Title']))
        elements.append(Paragraph(f"Report Date: {datetime.now().strftime('%B %d, %Y')}", styles["Normal"]))
        elements.append(Spacer(1, 20))

        # Farm Information
        farm_table = Table([[k, v] for k, v in farm_data.items()], colWidths=[200, 300])
        farm_table.setStyle(TableStyle([('GRID', (0, 0), (-1, -1), 1, colors.black)]))
        elements.append(Paragraph("Farm Information", styles['Heading2']))
        elements.append(farm_table)
        elements.append(Spacer(1, 20))

        # Soil Analysis
        soil_table = Table(soil_data, colWidths=[200, 200])
        soil_table.setStyle(TableStyle([('GRID', (0, 0), (-1, -1), 1, colors.black)]))
        elements.append(Paragraph("Soil Analysis Results", styles['Heading2']))
        elements.append(soil_table)
        elements.append(Spacer(1, 20))

        # Financial Summary
        financial_table = Table(financial_data, colWidths=[200, 200])
        financial_table.setStyle(TableStyle([('GRID', (0, 0), (-1, -1), 1, colors.black)]))
        elements.append(Paragraph("Financial Summary", styles['Heading2']))
        elements.append(financial_table)
        elements.append(Spacer(1, 20))

        # Build PDF
        doc.build(elements)
        pdf_buffer.seek(0)

        # Send PDF as a downloadable file
        return send_file(pdf_buffer, mimetype='application/pdf', as_attachment=True, download_name=f"Farm_Analysis_Report_{farm_id}.pdf")

    except Exception as e:
        return jsonify({"error": str(e)}), 500

if __name__ == '__main__':
    init_db()
    init_db2()

    # Start Arduino reading in background
    arduino_thread = threading.Thread(target=read_arduino_data, daemon=True)
    arduino_thread.start()
    app.run(debug=True)