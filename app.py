from flask import Flask, jsonify
from flask_cors import CORS
from datetime import datetime, date

import config
from database import init_database
from api import case_bp, fee_bp, achievement_bp, reservation_bp, notification_bp


def create_app():
    app = Flask(__name__)
    app.config.from_object(config)
    
    CORS(app, resources={r"/api/*": {"origins": "*"}})
    
    app.register_blueprint(case_bp)
    app.register_blueprint(fee_bp)
    app.register_blueprint(achievement_bp)
    app.register_blueprint(reservation_bp)
    app.register_blueprint(notification_bp)
    
    @app.route('/')
    def index():
        return jsonify({
            'name': '法院案件管理系统',
            'version': '1.0.0',
            'description': '案件全流程管理、诉讼费管控、司法成果审核、法庭预约、消息通知',
            'api_endpoints': {
                'cases': '/api/cases',
                'fees': '/api/fees',
                'achievements': '/api/achievements',
                'reservations': '/api/reservations',
                'notifications': '/api/notifications'
            }
        })
    
    @app.route('/api/health')
    def health_check():
        return jsonify({
            'status': 'healthy',
            'timestamp': datetime.now().isoformat()
        })
    
    @app.errorhandler(400)
    def bad_request(error):
        return jsonify({
            'success': False,
            'message': '请求参数错误',
            'error': str(error)
        }), 400
    
    @app.errorhandler(404)
    def not_found(error):
        return jsonify({
            'success': False,
            'message': '资源不存在',
            'error': str(error)
        }), 404
    
    @app.errorhandler(500)
    def internal_error(error):
        return jsonify({
            'success': False,
            'message': '服务器内部错误',
            'error': str(error)
        }), 500
    
    return app


def init_app(app):
    with app.app_context():
        init_database()
        print("数据库初始化完成")


if __name__ == '__main__':
    app = create_app()
    
    if config.DEBUG:
        init_app(app)
    
    print(f"服务器运行在 http://{config.HOST}:{config.PORT}")
    print(f"调试模式: {'开启' if config.DEBUG else '关闭'}")
    
    app.run(
        host=config.HOST,
        port=config.PORT,
        debug=config.DEBUG
    )
