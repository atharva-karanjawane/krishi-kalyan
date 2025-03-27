from datetime import datetime
import plotly.graph_objects as go
import plotly.express as px
import json

class SimplifiedFinancialAnalyzer:
    def __init__(self):
        # Standard equipment costs in India (2024)
        self.equipment_costs = {
            'tractor': {
                'cost': 650000,
                'maintenance': 25000,
                'lifespan': 15
            },
            'harvester': {
                'cost': 1200000,
                'maintenance': 35000,
                'lifespan': 12
            },
            'rotavator': {
                'cost': 125000,
                'maintenance': 8000,
                'lifespan': 10
            },
            'sprayer': {
                'cost': 45000,
                'maintenance': 3000,
                'lifespan': 8
            }
        }

    def analyze_financials(self, farm_data, inputs):
        """Simplified financial analysis"""
        try:
            area_hectares = farm_data['total_area'] / 10000

            # Calculate costs
            equipment_details = self._calculate_equipment_costs(inputs['equipment_selected'])
            operational_costs = self._calculate_operational_costs(
                area_hectares,
                inputs['crop_type'],
                inputs['current_yield'],
                equipment_details
            )

            # Calculate revenue
            revenue = self._calculate_revenue(
                area_hectares,
                inputs['current_yield'],
                inputs['market_price']
            )

            # Generate plots
            plots = self._generate_plots(operational_costs, revenue, equipment_details)

            return {
                'summary': {
                    'total_investment': equipment_details['total_cost'],
                    'annual_maintenance': operational_costs['annual_total'],
                    'expected_annual_revenue': revenue['annual'],
                    'break_even_months': self._calculate_break_even(
                        equipment_details['total_cost'],
                        revenue['annual'],
                        operational_costs['annual_total']
                    )
                },
                'monthly_breakdown': {
                    'income': round(revenue['annual'] / 12, 2),
                    'expenses': round(operational_costs['annual_total'] / 12, 2),
                    'profit': round((revenue['annual'] - operational_costs['annual_total']) / 12, 2)
                },
                'equipment_details': equipment_details,
                'plots': plots,
                'recommendations': self._generate_recommendations(
                    equipment_details,
                    revenue,
                    operational_costs
                )
            }

        except Exception as e:
            print(f"Error in financial analysis: {e}")
            return None

    def _calculate_equipment_costs(self, selected_equipment):
        """Calculate equipment-related costs"""
        total_cost = 0
        annual_maintenance = 0
        equipment_list = []

        for equip in selected_equipment:
            if equip in self.equipment_costs:
                cost = self.equipment_costs[equip]['cost']
                maintenance = self.equipment_costs[equip]['maintenance']
                total_cost += cost
                annual_maintenance += maintenance
                equipment_list.append({
                    'name': equip,
                    'cost': cost,
                    'maintenance': maintenance,
                    'lifespan': self.equipment_costs[equip]['lifespan']
                })

        return {
            'total_cost': total_cost,
            'annual_maintenance': annual_maintenance,
            'equipment_list': equipment_list
        }

    def _calculate_operational_costs(self, area, crop_type, yield_amount, equipment_details):
        """Calculate operational costs"""
        # Simplified cost calculations based on crop type and area
        labor_cost = area * 5000 * 12  # ₹5000 per hectare per month
        seed_cost = area * 8000  # Annual seed cost
        fertilizer_cost = area * 12000  # Annual fertilizer cost

        return {
            'labor': labor_cost,
            'seeds': seed_cost,
            'fertilizer': fertilizer_cost,
            'equipment_maintenance': equipment_details['annual_maintenance'],
            'annual_total': labor_cost + seed_cost + fertilizer_cost + equipment_details['annual_maintenance']
        }

    def _calculate_revenue(self, area, current_yield, market_price):
        """Calculate revenue projections"""
        annual_yield = current_yield * area
        annual_revenue = annual_yield * market_price

        return {
            'annual': annual_revenue,
            'monthly': annual_revenue / 12,
            'yield': annual_yield
        }

    def _calculate_break_even(self, investment, annual_revenue, annual_costs):
        """Calculate break-even period in months"""
        monthly_profit = (annual_revenue - annual_costs) / 12
        if monthly_profit > 0:
            return round(investment / monthly_profit, 1)
        return float('inf')

    def _generate_plots(self, costs, revenue, equipment):
        """Generate visualization plots"""
        plots = {}

        # 1. Monthly Cash Flow
        monthly_data = {
            'Income': revenue['monthly'],
            'Expenses': costs['annual_total'] / 12,
            'Net Profit': revenue['monthly'] - (costs['annual_total'] / 12)
        }

        fig = go.Figure(data=[
            go.Bar(
                name=key,
                y=[value],
                text=f'₹{value:,.2f}',
                textposition='auto',
            ) for key, value in monthly_data.items()
        ])
        fig.update_layout(
            title='Monthly Cash Flow Analysis',
            yaxis_title='Amount (₹)',
            barmode='group'
        )
        plots['cash_flow'] = json.loads(fig.to_json())

        # 2. Cost Breakdown Pie Chart
        cost_breakdown = {
            'Labor': costs['labor'],
            'Seeds': costs['seeds'],
            'Fertilizer': costs['fertilizer'],
            'Equipment Maintenance': costs['equipment_maintenance']
        }

        fig = px.pie(
            values=list(cost_breakdown.values()),
            names=list(cost_breakdown.keys()),
            title='Annual Cost Breakdown'
        )
        plots['cost_breakdown'] = json.loads(fig.to_json())

        # 3. Investment Recovery Timeline
        months = list(range(24))  # 2-year projection
        monthly_profit = (revenue['annual'] - costs['annual_total']) / 12
        cumulative_profit = [-equipment['total_cost']]  # Start with initial investment

        for _ in months[1:]:
            cumulative_profit.append(cumulative_profit[-1] + monthly_profit)

        fig = go.Figure()
        fig.add_trace(go.Scatter(
            x=months,
            y=cumulative_profit,
            mode='lines+markers',
            name='Cumulative Profit'
        ))
        fig.add_hline(y=0, line_dash="dash", line_color="red")
        fig.update_layout(
            title='Investment Recovery Timeline',
            xaxis_title='Months',
            yaxis_title='Cumulative Profit (₹)'
        )
        plots['recovery_timeline'] = json.loads(fig.to_json())

        return plots

    def _generate_recommendations(self, equipment, revenue, costs):
        """Generate farmer-friendly recommendations"""
        monthly_profit = (revenue['annual'] - costs['annual_total']) / 12
        roi_percentage = (monthly_profit * 12 / equipment['total_cost']) * 100

        recommendations = []

        # Financial health assessment
        if roi_percentage >= 25:
            recommendations.append({
                'type': 'success',
                'title': 'Strong Financial Returns',
                'message': 'Your investment shows excellent returns. Consider expanding operations in the future.'
            })
        elif roi_percentage >= 15:
            recommendations.append({
                'type': 'info',
                'title': 'Good Financial Returns',
                'message': 'Your investment shows good returns. Focus on optimizing operational costs.'
            })
        else:
            recommendations.append({
                'type': 'warning',
                'title': 'Moderate Returns',
                'message': 'Consider ways to increase yield or reduce operational costs.'
            })

        # Equipment-specific recommendations
        if equipment['total_cost'] > 0:
            recommendations.append({
                'type': 'info',
                'title': 'Equipment Maintenance',
                'message': f'Set aside ₹{equipment["annual_maintenance"]:,.2f} annually for equipment maintenance.'
            })

        # Cash flow management
        monthly_expenses = costs['annual_total'] / 12
        if monthly_expenses > monthly_profit:
            recommendations.append({
                'type': 'warning',
                'title': 'Cash Flow Management',
                'message': 'Consider maintaining an emergency fund of at least 3 months of expenses.'
            })

        return recommendations