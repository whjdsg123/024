from flask import Flask, jsonify
from flask_cors import CORS
from datetime import datetime, date
import atexit

import config
from database import init_database
from api import case_bp, fee_bp, achievement_bp, reservation_bp, notification_bp
from services import start_scheduler, stop_scheduler, scheduler_service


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
            'version': '1.1.0',
            'description': '案件全流程管理、诉讼费管控、司法成果审核、法庭预约、消息通知、定时调度',
            'features': {
                '案件管理': '立案、分案、审理、结案、归档全流程',
                '诉讼费管控': '按标的额计算、冻结、缴费、退费审批',
                '司法成果审核': '自动查重、提交审核、自动拦截高重复',
                '法庭预约': '权限分级预约、扫码签到、时长记录',
                '定时调度': '开庭提醒、审限预警、待办提醒自动发送'
            },
            'api_endpoints': {
                'cases': '/api/cases',
                'fees': '/api/fees',
                'achievements': '/api/achievements',
                'reservations': '/api/reservations',
                'notifications': '/api/notifications',
                'scheduler': '/api/scheduler'
            }
        })
    
    @app.route('/api/health')
    def health_check():
        return jsonify({
            'status': 'healthy',
            'timestamp': datetime.now().isoformat()
        })
    
    @app.route('/api/scheduler/status')
    def scheduler_status():
        jobs = scheduler_service.get_all_jobs()
        return jsonify({
            'success': True,
            'data': {
                'scheduler_running': scheduler_service._scheduler.running if scheduler_service._scheduler else False,
                'jobs': jobs,
                'job_count': len(jobs)
            }
        })
    
    @app.route('/api/scheduler/run-now/<job_id>', methods=['POST'])
    def run_job_now(job_id):
        success = scheduler_service.run_job_now(job_id)
        if success:
            return jsonify({
                'success': True,
                'message': f'已触发任务 {job_id} 立即执行'
            })
        else:
            return jsonify({
                'success': False,
                'message': f'任务 {job_id} 不存在'
            }), 404
    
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


def start_scheduler_service():
    if hasattr(config, 'SCHEDULER_ENABLED') and config.SCHEDULER_ENABLED:
        start_scheduler()
        print("定时任务调度器已启动")
        atexit.register(stop_scheduler)


if __name__ == '__main__':
    app = create_app()
    
    if config.DEBUG:
        init_app(app)
    
    start_scheduler_service()
    
    print(f"服务器运行在 http://{config.HOST}:{config.PORT}")
    print(f"调试模式: {'开启' if config.DEBUG else '关闭'}")
    print(f"定时调度: {'开启' if (hasattr(config, 'SCHEDULER_ENABLED') and config.SCHEDULER_ENABLED) else '关闭'}")
    
    app.run(
        host=config.HOST,
        port=config.PORT,
        debug=config.DEBUG,
        use_reloader=False
    )
