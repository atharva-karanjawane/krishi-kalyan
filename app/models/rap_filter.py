# models/filter_rap.py

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.preprocessing import StandardScaler
from sklearn.model_selection import train_test_split
import json
import pickle
from datetime import datetime
from database import get_farm_data, get_recent_sensor_data, get_all_raps, save_rap_analysis

class RAPFilterModel:
    def __init__(self, model_path='models/rap_model.pkl'):
        # Define feature names as class attribute
        self.feature_names = [
            'temperature', 'humidity', 'nitrogen', 'phosphorus',
            'potassium', 'soil_conductivity', 'soil_type_compatible',
            'season_compatible', 'complexity_score',
            'environmental_score', 'economic_score'
        ]

        self.model_path = model_path
        try:
            print("Attempting to load existing model...")
            with open(model_path, 'rb') as f:
                self.model = pickle.load(f)
            print("Existing model loaded successfully!")
        except:
            print("No existing model found. Training new model...")
            self.model = self._train_new_model()
            print("New model trained and saved!")

    def _create_training_data(self):
        """Create sample training data with consistent feature names"""
        # Generate sample data
        n_samples = 1000
        data = {
            'temperature': np.random.uniform(15, 35, n_samples),
            'humidity': np.random.uniform(40, 80, n_samples),
            'nitrogen': np.random.uniform(20, 60, n_samples),
            'phosphorus': np.random.uniform(20, 50, n_samples),
            'potassium': np.random.uniform(20, 50, n_samples),
            'soil_conductivity': np.random.uniform(0.2, 2.0, n_samples),
            'soil_type_compatible': np.random.choice([0, 1], n_samples),
            'season_compatible': np.random.choice([0, 1], n_samples),
            'complexity_score': np.random.uniform(0, 1, n_samples),
            'environmental_score': np.random.uniform(0, 1, n_samples),
            'economic_score': np.random.uniform(0, 1, n_samples)
        }

        # Create DataFrame with predefined feature names
        df = pd.DataFrame(data, columns=self.feature_names)

        # Create target variable
        df['success'] = (
            (df['soil_type_compatible'] == 1) &
            (df['season_compatible'] == 1) &
            (df['temperature'].between(20, 30)) &
            (df['humidity'].between(50, 70)) &
            (df['nitrogen'].between(30, 50)) &
            (df['phosphorus'].between(30, 40)) &
            (df['potassium'].between(30, 40))
        ).astype(int)

        # Add noise
        noise = np.random.choice([0, 1], size=len(df), p=[0.9, 0.1])
        df['success'] = df['success'] ^ noise

        X = df[self.feature_names]  # Use predefined feature names
        y = df['success']

        return X, y

    def _prepare_feature_vector(self, farm_data, sensor_data):
        """Prepare feature vector with consistent feature names"""
        # Calculate averages of sensor data
        if not sensor_data:
            print("No sensor data available, using default values...")
            avg_sensors = {
                'temperature': 25.0,
                'humidity': 60.0,
                'nitrogen': 40.0,
                'phosphorus': 35.0,
                'potassium': 35.0,
                'soil_conductivity': 1.0
            }
        else:
            avg_sensors = {
                'temperature': np.mean([d.get('temperature', 25.0) for d in sensor_data]),
                'humidity': np.mean([d.get('humidity', 60.0) for d in sensor_data]),
                'nitrogen': np.mean([d.get('nitrogen', 40.0) for d in sensor_data]),
                'phosphorus': np.mean([d.get('phosphorus', 35.0) for d in sensor_data]),
                'potassium': np.mean([d.get('potassium', 35.0) for d in sensor_data]),
                'soil_conductivity': np.mean([d.get('soil_conductivity', 1.0) for d in sensor_data])
            }

        # Create feature dictionary with all features
        features_dict = {
            'temperature': avg_sensors['temperature'],
            'humidity': avg_sensors['humidity'],
            'nitrogen': avg_sensors['nitrogen'],
            'phosphorus': avg_sensors['phosphorus'],
            'potassium': avg_sensors['potassium'],
            'soil_conductivity': avg_sensors['soil_conductivity'],
            'soil_type_compatible': 1 if farm_data.get('soil_type') in ['loamy', 'clay'] else 0,
            'season_compatible': 1 if self._get_current_season() in ['spring', 'summer'] else 0,
            'complexity_score': 0.5,
            'environmental_score': 0.5,
            'economic_score': 0.5
        }

        # Create DataFrame with consistent feature names
        features_df = pd.DataFrame([features_dict], columns=self.feature_names)
        return features_df

    def analyze_farm(self, farm_id):
        try:
            # Get farm data
            farm_data = get_farm_data(farm_id)
            if not farm_data:
                print("Error: Farm data not found")
                return None

            # Get sensor data
            sensor_data = get_recent_sensor_data(farm_id)
            print(f"Retrieved sensor data: {sensor_data}")

            # Get all RAPs
            raps = get_all_raps()
            if not raps:
                print("Error: No RAPs found in database")
                return None

            print(f"Retrieved {len(raps)} RAPs from database")

            # Prepare features
            features = self._prepare_feature_vector(farm_data, sensor_data)

            # Get prediction probability
            success_prob = self.model.predict_proba(features)[0][1]
            print(f"Calculated success probability: {success_prob}")

            results = []
            for rap in raps:
                compatibility_score = success_prob * 100
                recommendations = self._generate_recommendations(
                    farm_data, sensor_data, rap, compatibility_score
                )

                result = {
                    'rap_id': rap['rap_id'],
                    'name': rap['name'],
                    'description': rap['description'],
                    'compatibility_score': round(compatibility_score, 2),
                    'recommendations': recommendations
                }
                results.append(result)

                # Save each analysis individually
                try:
                    analysis_data = {
                        'farm_id': farm_id,
                        'rap_id': result['rap_id'],
                        'compatibility_score': result['compatibility_score'],
                        'environmental_score': 0.0,
                        'economic_score': 0.0,
                        'predicted_success_rate': result['compatibility_score'],
                        'recommendations': result['recommendations']
                    }
                    saved = save_rap_analysis(analysis_data)
                    if not saved:
                        print(f"Failed to save analysis for RAP {result['rap_id']}")
                except Exception as e:
                    print(f"Error saving analysis for RAP {result['rap_id']}: {str(e)}")

            # Sort by compatibility score
            results.sort(key=lambda x: x['compatibility_score'], reverse=True)
            return results[:5]

        except Exception as e:
            print(f"Error in analyze_farm: {str(e)}")
            return None

    def _get_current_season(self):
        month = datetime.now().month
        if month in [12, 1, 2]: return 'winter'
        elif month in [3, 4, 5]: return 'spring'
        elif month in [6, 7, 8]: return 'summer'
        else: return 'autumn'

    def _generate_recommendations(self, farm_data, sensor_data, rap, compatibility_score):
        recommendations = []

        # Note if using mock data
        if not sensor_data:
            recommendations.append("NOTE: Analysis based on default sensor values")

        # Basic recommendations based on compatibility score
        if compatibility_score >= 80:
            recommendations.append("Highly compatible with current farm conditions")
        elif compatibility_score >= 60:
            recommendations.append("Moderately compatible - monitor conditions closely")
        else:
            recommendations.append("Consider alternative practices or timing")

        # Season-based recommendation
        current_season = self._get_current_season()
        suitable_seasons = json.loads(rap['suitable_seasons'])
        if current_season not in suitable_seasons:
            recommendations.append(f"Best implemented in {', '.join(suitable_seasons)}")

        # Soil-based recommendation
        suitable_soils = json.loads(rap['suitable_soil_types'])
        if farm_data['soil_type'] not in suitable_soils:
            recommendations.append("Soil amendments may be required")

        return recommendations