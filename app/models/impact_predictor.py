# models/impact_predictor.py

import numpy as np
from sklearn.ensemble import RandomForestRegressor
import joblib
import os
import json
from database import get_db_connection

class ImpactPredictor:
    def __init__(self):
        self.env_model_path = 'models/saved/environmental_impact_model.joblib'
        self.eco_model_path = 'models/saved/economic_impact_model.joblib'

        # Initialize or load models
        self.env_model = self._load_or_create_env_model()
        self.eco_model = self._load_or_create_eco_model()

    def _load_or_create_env_model(self):
        try:
            if os.path.exists(self.env_model_path):
                print("Loading existing environmental impact model...")
                return joblib.load(self.env_model_path)
            else:
                print("Creating new environmental impact model...")
                model = RandomForestRegressor(n_estimators=100, random_state=42)
                self._train_env_model(model)
                return model
        except Exception as e:
            print(f"Error loading environmental model: {str(e)}")
            return RandomForestRegressor(n_estimators=100, random_state=42)

    def _load_or_create_eco_model(self):
        try:
            if os.path.exists(self.eco_model_path):
                print("Loading existing economic impact model...")
                return joblib.load(self.eco_model_path)
            else:
                print("Creating new economic impact model...")
                model = RandomForestRegressor(n_estimators=100, random_state=42)
                self._train_eco_model(model)
                return model
        except Exception as e:
            print(f"Error loading economic model: {str(e)}")
            return RandomForestRegressor(n_estimators=100, random_state=42)

    def _prepare_env_features(self, farm_data, rap_data, sensor_data):
        """Prepare features for environmental impact prediction"""
        features = {
            'area': farm_data['total_area'],
            'soil_type_score': self._get_soil_type_score(farm_data['soil_type']),
            'temperature': sensor_data.get('temperature', 25),
            'humidity': sensor_data.get('humidity', 60),
            'nitrogen': sensor_data.get('nitrogen', 20),
            'phosphorus': sensor_data.get('phosphorus', 20),
            'potassium': sensor_data.get('potassium', 20),
            'rap_complexity': rap_data.get('complexity_score', 0.5)
        }
        return np.array([list(features.values())])

    def _prepare_eco_features(self, farm_data, rap_data, market_data=None):
        """Prepare features for economic impact prediction"""
        if market_data is None:
            market_data = self._get_default_market_data()

        features = {
            'area': farm_data['total_area'],
            'current_yield': market_data.get('average_yield', 0),
            'market_price': market_data.get('market_price', 0),
            'implementation_cost': rap_data.get('implementation_cost', 0),
            'maintenance_cost': rap_data.get('maintenance_cost', 0),
            'subsidy_eligible': 1 if rap_data.get('subsidy_eligible', False) else 0
        }
        return np.array([list(features.values())])

    def predict_environmental_impact(self, farm_id, rap_id):
        """Predict environmental impact metrics for a given farm and RAP"""
        try:
            with get_db_connection() as conn:
                cursor = conn.cursor()

                # Get farm data
                cursor.execute('SELECT * FROM farm_details WHERE farm_id = ?', (farm_id,))
                farm_data = dict(cursor.fetchone())

                # Get RAP data
                cursor.execute('SELECT * FROM rap_catalog WHERE rap_id = ?', (rap_id,))
                rap_data = dict(cursor.fetchone())

                # Get latest sensor data
                cursor.execute('''
                    SELECT * FROM farm_sensor_data
                    WHERE farm_id = ?
                    ORDER BY timestamp DESC LIMIT 1
                ''', (farm_id,))
                sensor_data = cursor.fetchone()
                sensor_data = dict(sensor_data) if sensor_data else {}

            # Prepare features and predict
            features = self._prepare_env_features(farm_data, rap_data, sensor_data)
            predictions = self.env_model.predict(features)[0]

            # Structure the results
            impact_results = {
                'soil_health_score': round(predictions[0], 2),
                'carbon_reduction_tons': round(predictions[1], 2),
                'water_saved_liters': round(predictions[2], 2),
                'biodiversity_impact': round(predictions[3], 2),
                'erosion_prevention': round(predictions[4], 2)
            }

            # Save predictions to database
            self._save_environmental_impact(farm_id, rap_id, impact_results)

            return impact_results

        except Exception as e:
            print(f"Error predicting environmental impact: {str(e)}")
            return None

    def predict_economic_impact(self, farm_id, rap_id):
        """Predict economic impact metrics for a given farm and RAP"""
        try:
            with get_db_connection() as conn:
                cursor = conn.cursor()

                # Get farm data
                cursor.execute('SELECT * FROM farm_details WHERE farm_id = ?', (farm_id,))
                farm_data = dict(cursor.fetchone())

                # Get RAP data
                cursor.execute('SELECT * FROM rap_catalog WHERE rap_id = ?', (rap_id,))
                rap_data = dict(cursor.fetchone())

                # Get market data (you might want to create a separate table for this)
                market_data = self._get_default_market_data()

            # Prepare features and predict
            features = self._prepare_eco_features(farm_data, rap_data, market_data)
            predictions = self.eco_model.predict(features)[0]

            # Structure the results
            impact_results = {
                'initial_cost': round(predictions[0], 2),
                'subsidy_amount': round(predictions[1], 2),
                'expected_yield_increase': round(predictions[2], 2),
                'roi_percentage': round(predictions[3], 2),
                'payback_period_months': round(predictions[4], 2),
                'projected_profit': round(predictions[5], 2)
            }

            # Save predictions to database
            self._save_economic_impact(farm_id, rap_id, impact_results)

            return impact_results

        except Exception as e:
            print(f"Error predicting economic impact: {str(e)}")
            return None

    def _save_environmental_impact(self, farm_id, rap_id, impact_results):
        """Save environmental impact predictions to database"""
        try:
            with get_db_connection() as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    INSERT INTO environmental_impact (
                        rap_id, soil_health_score, carbon_reduction_tons,
                        water_saved_liters, biodiversity_impact_score,
                        soil_erosion_prevention_score
                    ) VALUES (?, ?, ?, ?, ?, ?)
                ''', (
                    rap_id,
                    impact_results['soil_health_score'],
                    impact_results['carbon_reduction_tons'],
                    impact_results['water_saved_liters'],
                    impact_results['biodiversity_impact'],
                    impact_results['erosion_prevention']
                ))
        except Exception as e:
            print(f"Error saving environmental impact: {str(e)}")

    def _save_economic_impact(self, farm_id, rap_id, impact_results):
        """Save economic impact predictions to database"""
        try:
            with get_db_connection() as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    INSERT INTO economic_impact (
                        rap_id, initial_cost, subsidy_amount,
                        expected_yield_increase, roi_percentage,
                        payback_period_months
                    ) VALUES (?, ?, ?, ?, ?, ?)
                ''', (
                    rap_id,
                    impact_results['initial_cost'],
                    impact_results['subsidy_amount'],
                    impact_results['expected_yield_increase'],
                    impact_results['roi_percentage'],
                    impact_results['payback_period_months']
                ))
        except Exception as e:
            print(f"Error saving economic impact: {str(e)}")

    def _get_soil_type_score(self, soil_type):
        """Convert soil type to numerical score"""
        soil_scores = {
            'clay': 0.7,
            'loamy': 0.9,
            'sandy': 0.5,
            'silt': 0.6,
            'clay-loam': 0.8,
            'sandy-loam': 0.7,
            'silt-loam': 0.75
        }
        return soil_scores.get(soil_type.lower(), 0.5)

    def _get_default_market_data(self):
        """Return default market data"""
        return {
            'average_yield': 1000,  # kg per hectare
            'market_price': 50,     # price per kg
            'labor_cost': 200,      # per day
            'input_costs': 5000     # per hectare
        }

    def _train_env_model(self, model):
        """Train environmental impact model with sample data"""
        # Generate sample training data
        X_train = np.random.rand(100, 8)  # 8 features
        y_train = np.random.rand(100, 5)  # 5 target variables

        # Train model
        model.fit(X_train, y_train)

        # Save model
        os.makedirs(os.path.dirname(self.env_model_path), exist_ok=True)
        joblib.dump(model, self.env_model_path)

    def _train_eco_model(self, model):
        """Train economic impact model with sample data"""
        # Generate sample training data
        X_train = np.random.rand(100, 6)  # 6 features
        y_train = np.random.rand(100, 6)  # 6 target variables

        # Train model
        model.fit(X_train, y_train)

        # Save model
        os.makedirs(os.path.dirname(self.eco_model_path), exist_ok=True)
        joblib.dump(model, self.eco_model_path)