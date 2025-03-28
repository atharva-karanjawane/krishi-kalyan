import sqlite3
import os
from datetime import datetime, timedelta
import pytz
import json
from contextlib import contextmanager

IST = pytz.timezone('Asia/Kolkata')

DB_PATH = 'instance'
if not os.path.exists(DB_PATH):
    os.makedirs(DB_PATH)

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(PROJECT_ROOT, 'app/instance')
DB_FILE = os.path.join(DB_PATH, 'users.db')

@contextmanager
def get_db_connection():
    conn = None
    try:
        if not os.path.exists(DB_PATH):
            os.makedirs(DB_PATH)
        conn = sqlite3.connect(DB_FILE)
        conn.row_factory = sqlite3.Row
        yield conn
    finally:
        if conn:
            conn.commit()
            conn.close()

@contextmanager
def get_db_connection2():
    conn = None
    try:
        DB_PATH = os.path.join(PROJECT_ROOT, 'app')
        DB_FILE = os.path.join(DB_PATH, 'soil_data.db')

        if not os.path.exists(DB_PATH):
            os.makedirs(DB_PATH)
        conn = sqlite3.connect(DB_FILE)
        conn.row_factory = sqlite3.Row
        yield conn
    finally:
        if conn:
            conn.commit()
            conn.close()

def init_db():
    with get_db_connection() as conn:
        cursor = conn.cursor()

        # Users table
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            last_login TIMESTAMP
        )
        ''')

        # Farm Details table
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS farm_details (
            farm_id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            farm_name TEXT NOT NULL,
            width FLOAT NOT NULL,
            length FLOAT NOT NULL,
            total_area FLOAT NOT NULL,
            soil_type TEXT NOT NULL,
            last_harvest_crop TEXT,
            last_harvest_date DATE,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users (user_id)
        )
        ''')

        # IoT Sensor Data table
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS farm_sensor_data (
            data_id INTEGER PRIMARY KEY AUTOINCREMENT,
            farm_id INTEGER NOT NULL,
            timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            nitrogen FLOAT,
            phosphorus FLOAT,
            potassium FLOAT,
            humidity FLOAT,
            soil_conductivity FLOAT,
            temperature FLOAT,
            weather_description TEXT,
            FOREIGN KEY (farm_id) REFERENCES farm_details (farm_id)
        )
        ''')

        # RAP catalog table
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS rap_catalog (
            rap_id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            description TEXT,
            suitable_soil_types TEXT,
            suitable_seasons TEXT,
            min_temperature FLOAT,
            max_temperature FLOAT,
            min_humidity FLOAT,
            max_humidity FLOAT,
            min_npk_values TEXT,
            max_npk_values TEXT,
            implementation_guide TEXT,
            success_rate FLOAT,
            complexity_score FLOAT,
            resource_requirement TEXT,
            environmental_impact_score FLOAT,
            economic_impact_score FLOAT,
            training_data TEXT,
            last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        ''')

        # RAP Analysis Results table
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS rap_analysis_results (
            analysis_id INTEGER PRIMARY KEY AUTOINCREMENT,
            farm_id INTEGER,
            rap_id INTEGER,
            compatibility_score FLOAT,
            environmental_score FLOAT,
            economic_score FLOAT,
            analysis_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            predicted_success_rate FLOAT,
            recommendations TEXT,
            FOREIGN KEY (farm_id) REFERENCES farm_details (farm_id),
            FOREIGN KEY (rap_id) REFERENCES rap_catalog (rap_id)
        )
        ''')

        # Environmental Impact table
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS environmental_impact (
            impact_id INTEGER PRIMARY KEY AUTOINCREMENT,
            rap_id INTEGER NOT NULL,
            analysis_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            soil_health_score FLOAT,
            carbon_reduction_tons FLOAT,
            water_saved_liters FLOAT,
            biodiversity_impact_score FLOAT,
            soil_erosion_prevention_score FLOAT,
            farm_id INTEGER,
            FOREIGN KEY (rap_id) REFERENCES rap_catalog (rap_id),
            FOREIGN KEY (farm_id) REFERENCES farm_details (farm_id)
        )
        ''')
        
        # Economic Impact table
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS economic_impact (
            impact_id INTEGER PRIMARY KEY AUTOINCREMENT,
            rap_id INTEGER NOT NULL,
            analysis_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            initial_cost FLOAT,
            subsidy_amount FLOAT,
            expected_yield_increase FLOAT,
            roi_percentage FLOAT,
            payback_period_months INTEGER,
            projected_profit FLOAT,
            farm_id INTEGER,
            FOREIGN KEY (rap_id) REFERENCES rap_catalog (rap_id),
            FOREIGN KEY (farm_id) REFERENCES farm_details (farm_id)
        )
        ''')

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS SensorReadings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
            moisture REAL,
            conductivity REAL,
            nitrogen REAL,
            phosphorus REAL,
            potassium REAL
        )
        """)
        # conn.commit()
        # conn.close()
        # print("Database setup complete")

def get_farm_data(farm_id):
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT * FROM farm_details WHERE farm_id = ?', (farm_id,))
            farm_data = cursor.fetchone()
            return dict(farm_data) if farm_data else None
    except Exception as e:
        print(f"Error getting farm data: {str(e)}")
        return None

def get_recent_sensor_data(farm_id, days=7):
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT * FROM farm_sensor_data
                WHERE farm_id = ?
                AND timestamp >= datetime('now', ?)
                ORDER BY timestamp DESC
            ''', (farm_id, f'-{days} days'))
            sensor_data = cursor.fetchall()
            return [dict(row) for row in sensor_data] if sensor_data else None
    except Exception as e:
        print(f"Error getting sensor data: {str(e)}")
        return None

def get_all_raps():
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT * FROM rap_catalog')
            raps = cursor.fetchall()
            return [dict(rap) for rap in raps] if raps else None
    except Exception as e:
        print(f"Error getting RAPs: {str(e)}")
        return None

def save_rap_analysis(analysis_results):
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO rap_analysis_results
                (farm_id, rap_id, compatibility_score, environmental_score,
                 economic_score, predicted_success_rate, recommendations)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            ''', (
                analysis_results['farm_id'],
                analysis_results['rap_id'],
                analysis_results['compatibility_score'],
                analysis_results['environmental_score'],
                analysis_results['economic_score'],
                analysis_results['predicted_success_rate'],
                json.dumps(analysis_results['recommendations'])
            ))
            print(f"Analysis saved for farm {analysis_results['farm_id']} and RAP {analysis_results['rap_id']}")
            return True
    except Exception as e:
        print(f"Error saving analysis: {str(e)}")
        return False

def get_rap_analysis_results(farm_id):
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT r.*, c.name as rap_name
                FROM rap_analysis_results r
                JOIN rap_catalog c ON r.rap_id = c.rap_id
                WHERE r.farm_id = ?
                ORDER BY r.analysis_date DESC
            ''', (farm_id,))
            results = cursor.fetchall()
            return [dict(row) for row in results] if results else None
    except Exception as e:
        print(f"Error getting analysis results: {str(e)}")
        return None

def add_sample_raps():
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()  # Initialize cursor inside the context manager

            sample_raps = [
            {
                'name': 'Conservation Tillage',
                'description': 'Minimum soil disturbance technique maintaining 30-60% crop residue coverage, reducing erosion by up to 60% while preserving soil structure',
                'suitable_soil_types': json.dumps(['clay', 'loamy', 'clay-loam']),
                'suitable_seasons': json.dumps(['spring', 'autumn']),
                'min_temperature': 10.0,
                'max_temperature': 35.0,
                'min_humidity': 30.0,
                'max_humidity': 70.0,
                'min_npk_values': json.dumps({'N': 15, 'P': 10, 'K': 15}),
                'max_npk_values': json.dumps({'N': 45, 'P': 35, 'K': 40}),
                'implementation_guide': '''
                    1. Assess current soil compaction levels
                    2. Select appropriate tillage depth (4-6 inches)
                    3. Maintain crop residue coverage >30%
                    4. Monitor soil moisture levels
                    5. Implement controlled traffic patterns
                    6. Regular soil structure assessment
                '''
            },
            {
                'name': 'Multi-Species Cover Cropping',
                'description': 'Strategic planting of diverse species including legumes (40%), grasses (40%), and brassicas (20%) to maximize soil benefits and biodiversity',
                'suitable_soil_types': json.dumps(['loamy', 'sandy-loam', 'silt-loam']),
                'suitable_seasons': json.dumps(['autumn', 'spring']),
                'min_temperature': 5.0,
                'max_temperature': 30.0,
                'min_humidity': 40.0,
                'max_humidity': 75.0,
                'min_npk_values': json.dumps({'N': 20, 'P': 15, 'K': 20}),
                'max_npk_values': json.dumps({'N': 50, 'P': 40, 'K': 45}),
                'implementation_guide': '''
                    1. Select compatible species mix
                    2. Time planting with main crop harvest
                    3. Ensure proper seed-to-soil contact
                    4. Monitor biomass accumulation
                    5. Plan termination timing
                    6. Test soil biological activity
                '''
            },
            {
                'name': 'Contour Strip Cropping',
                'description': 'Alternating 15-30m strips of row crops with soil-conserving crops along field contours, reducing soil erosion by up to 50%',
                'suitable_soil_types': json.dumps(['loamy', 'clay-loam', 'silt-loam']),
                'suitable_seasons': json.dumps(['spring']),
                'min_temperature': 15.0,
                'max_temperature': 32.0,
                'min_humidity': 35.0,
                'max_humidity': 65.0,
                'min_npk_values': json.dumps({'N': 25, 'P': 20, 'K': 25}),
                'max_npk_values': json.dumps({'N': 55, 'P': 45, 'K': 50}),
                'implementation_guide': '''
                    1. Map field contours accurately
                    2. Plan strip widths based on slope
                    3. Select compatible crop combinations
                    4. Implement proper rotation sequence
                    5. Maintain strip boundaries
                    6. Monitor erosion patterns
                '''
            },
            {
                'name': 'Integrated Nutrient Management',
                'description': 'Combining organic and inorganic nutrient sources with soil testing to optimize fertility while reducing chemical inputs by 30-40%',
                'suitable_soil_types': json.dumps(['all']),
                'suitable_seasons': json.dumps(['spring', 'summer', 'autumn']),
                'min_temperature': 12.0,
                'max_temperature': 35.0,
                'min_humidity': 30.0,
                'max_humidity': 80.0,
                'min_npk_values': json.dumps({'N': 20, 'P': 15, 'K': 20}),
                'max_npk_values': json.dumps({'N': 60, 'P': 45, 'K': 50}),
                'implementation_guide': '''
                    1. Conduct comprehensive soil testing
                    2. Calculate nutrient budgets
                    3. Integrate organic amendments
                    4. Time applications optimally
                    5. Monitor crop response
                    6. Adjust rates based on results
                '''
            },
            {
                'name': 'Agroforestry Alley Cropping',
                'description': 'Incorporating rows of trees/shrubs at 15-40m intervals with crops, creating beneficial microclimates and increasing biodiversity',
                'suitable_soil_types': json.dumps(['loamy', 'clay-loam', 'silt-loam']),
                'suitable_seasons': json.dumps(['spring', 'summer']),
                'min_temperature': 10.0,
                'max_temperature': 35.0,
                'min_humidity': 35.0,
                'max_humidity': 75.0,
                'min_npk_values': json.dumps({'N': 20, 'P': 15, 'K': 20}),
                'max_npk_values': json.dumps({'N': 50, 'P': 40, 'K': 45}),
                'implementation_guide': '''
                    1. Select compatible tree species
                    2. Design optimal spacing
                    3. Establish windbreak patterns
                    4. Manage root competition
                    5. Plan pruning schedule
                    6. Monitor biodiversity indicators
                '''
            },
            {
                'name': 'Precision Irrigation Management',
                'description': 'Using soil moisture sensors and weather data to optimize irrigation, reducing water usage by 20-30% while maintaining yield',
                'suitable_soil_types': json.dumps(['sandy', 'loamy', 'sandy-loam']),
                'suitable_seasons': json.dumps(['spring', 'summer']),
                'min_temperature': 15.0,
                'max_temperature': 40.0,
                'min_humidity': 25.0,
                'max_humidity': 65.0,
                'min_npk_values': json.dumps({'N': 25, 'P': 20, 'K': 25}),
                'max_npk_values': json.dumps({'N': 55, 'P': 45, 'K': 50}),
                'implementation_guide': '''
                    1. Install soil moisture sensors
                    2. Set up weather monitoring
                    3. Calculate crop water needs
                    4. Implement irrigation zones
                    5. Monitor soil moisture trends
                    6. Adjust schedules seasonally
                '''
            },
            {
                'name': 'Crop-Livestock Integration',
                'description': 'Systematic rotation of grazing livestock with crops, improving soil organic matter by 2-5% annually while diversifying income',
                'suitable_soil_types': json.dumps(['loamy', 'clay-loam', 'sandy-loam']),
                'suitable_seasons': json.dumps(['all']),
                'min_temperature': 5.0,
                'max_temperature': 35.0,
                'min_humidity': 30.0,
                'max_humidity': 80.0,
                'min_npk_values': json.dumps({'N': 25, 'P': 20, 'K': 25}),
                'max_npk_values': json.dumps({'N': 60, 'P': 50, 'K': 55}),
                'implementation_guide': '''
                    1. Select compatible livestock
                    2. Design paddock system
                    3. Plan grazing rotation
                    4. Manage crop residue grazing
                    5. Monitor soil compaction
                    6. Adjust stocking rates
                '''
            },
            {
                'name': 'Biological Pest Management',
                'description': 'Using beneficial insects, trap crops, and natural predators to reduce pest pressure by 40-60% while minimizing chemical inputs',
                'suitable_soil_types': json.dumps(['all']),
                'suitable_seasons': json.dumps(['spring', 'summer', 'autumn']),
                'min_temperature': 15.0,
                'max_temperature': 35.0,
                'min_humidity': 40.0,
                'max_humidity': 75.0,
                'min_npk_values': json.dumps({'N': 20, 'P': 15, 'K': 20}),
                'max_npk_values': json.dumps({'N': 50, 'P': 40, 'K': 45}),
                'implementation_guide': '''
                    1. Identify key pest species
                    2. Select beneficial insects
                    3. Plant trap crops strategically
                    4. Establish habitat corridors
                    5. Monitor pest populations
                    6. Maintain predator habitats
                '''
            }
        ]

            for rap in sample_raps:
                try:
                    # Add success_rate, complexity_score, and impact scores
                    cursor.execute('''
                        INSERT OR REPLACE INTO rap_catalog (
                            name, description, suitable_soil_types, suitable_seasons,
                            min_temperature, max_temperature, min_humidity, max_humidity,
                            min_npk_values, max_npk_values, implementation_guide,
                            success_rate, complexity_score, environmental_impact_score,
                            economic_impact_score
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ''', (
                        rap['name'],
                        rap['description'],
                        rap['suitable_soil_types'],
                        rap['suitable_seasons'],
                        rap['min_temperature'],
                        rap['max_temperature'],
                        rap['min_humidity'],
                        rap['max_humidity'],
                        rap['min_npk_values'],
                        rap['max_npk_values'],
                        rap['implementation_guide'],
                        0.75,  # Default success_rate (75%)
                        0.5,   # Default complexity_score (medium)
                        0.8,   # Default environmental_impact_score (high)
                        0.7    # Default economic_impact_score (good)
                    ))
                    print(f"Added/Updated RAP: {rap['name']}")
                except Exception as e:
                    print(f"Error adding RAP {rap['name']}: {str(e)}")
                    continue  # Continue with next RAP if one fails

            print("Sample RAPs database updated successfully")
            return True

    except Exception as e:
        print(f"Database error in add_sample_raps: {str(e)}")
        return False

if __name__ == "__main__":
    init_db()
    add_sample_raps()
    print("Database initialized and sample data added successfully!")
