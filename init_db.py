import sys
from datetime import datetime, date, timedelta

from database import get_session, init_database, drop_database
from models import (
    User, Case, CaseType, CaseStatus,
    Room, RoomType, CourtFee, FeeStatus,
    JudicialAchievement, AchievementType, AchievementStatus,
    RoomReservation, ReservationStatus, NotificationTemplate, MessageType, Todo
)
import config


def create_admin_user(session):
    admin = User(
        username='admin',
        password_hash='admin123',
        name='系统管理员',
        role='管理员',
        department='审管办',
        email='admin@court.gov.cn',
        phone='010-12345678'
    )
    session.add(admin)
    session.flush()
    print(f"创建用户: {admin.username} ({admin.name})")
    return admin


def create_judge_user(session):
    judge = User(
        username='judge1',
        password_hash='judge123',
        name='张三',
        role='法官',
        department='民事审判庭',
        email='judge1@court.gov.cn',
        phone='010-87654321'
    )
    session.add(judge)
    session.flush()
    print(f"创建用户: {judge.username} ({judge.name})")
    return judge


def create_clerk_user(session):
    clerk = User(
        username='clerk1',
        password_hash='clerk123',
        name='李四',
        role='书记员',
        department='民事审判庭',
        email='clerk1@court.gov.cn',
        phone='010-11112222'
    )
    session.add(clerk)
    session.flush()
    print(f"创建用户: {clerk.username} ({clerk.name})")
    return clerk


def create_sample_cases(session, judge, clerk):
    cases_data = [
        {
            'title': '张三诉李四民间借贷纠纷案',
            'case_type': CaseType.CIVIL,
            'plaintiff': '张三',
            'defendant': '李四',
            'subject_matter': '民间借贷',
            'claim_amount': 500000.0,
            'description': '原告张三诉称，2024年3月，被告李四因资金周转需要向原告借款人民币50万元，约定2024年9月还款，但到期后被告未按约定还款。',
            'judge': judge,
            'assignee': clerk,
            'status': CaseStatus.HEARING,
            'filing_date': date(2025, 1, 15),
            'hearing_date': datetime(2025, 5, 15, 9, 0),
            'deadline': date(2025, 7, 15)
        },
        {
            'title': '王五诉某公司买卖合同纠纷案',
            'case_type': CaseType.CIVIL,
            'plaintiff': '王五',
            'defendant': '某某科技有限公司',
            'third_party': '某某担保公司',
            'subject_matter': '买卖合同',
            'claim_amount': 1200000.0,
            'description': '原告王五与被告某某科技有限公司签订设备买卖合同，原告已支付全部货款，但被告未按约定交付设备。',
            'judge': judge,
            'assignee': clerk,
            'status': CaseStatus.ASSIGNED,
            'filing_date': date(2025, 3, 10),
            'hearing_date': None,
            'deadline': date(2025, 9, 10)
        },
        {
            'title': '李某某盗窃案',
            'case_type': CaseType.CRIMINAL,
            'defendant': '李某某',
            'subject_matter': '盗窃',
            'claim_amount': 0,
            'description': '公诉机关指控，被告人李某某于2025年2月在某商场盗窃价值人民币8000元的财物。',
            'judge': judge,
            'assignee': clerk,
            'status': CaseStatus.CLOSED,
            'filing_date': date(2025, 2, 20),
            'hearing_date': datetime(2025, 3, 20, 14, 0),
            'deadline': date(2025, 5, 20)
        }
    ]
    
    created_cases = []
    for i, data in enumerate(cases_data):
        case_number = f"(2025){data['case_type'].value}初字第{1001+i:04d}号"
        
        case = Case(
            case_number=case_number,
            title=data['title'],
            case_type=data['case_type'],
            status=data['status'],
            plaintiff=data.get('plaintiff'),
            defendant=data.get('defendant'),
            third_party=data.get('third_party'),
            subject_matter=data.get('subject_matter'),
            claim_amount=data.get('claim_amount'),
            description=data.get('description'),
            judge_id=data['judge'].id if data.get('judge') else None,
            assignee_id=data['assignee'].id if data.get('assignee') else None,
            filing_date=data.get('filing_date'),
            hearing_date=data.get('hearing_date'),
            deadline=data.get('deadline')
        )
        session.add(case)
        session.flush()
        created_cases.append(case)
        print(f"创建案件: {case.case_number} - {case.title}")
    
    return created_cases


def create_sample_rooms(session):
    rooms_data = [
        {
            'name': '第一法庭',
            'room_type': RoomType.COURTROOM,
            'capacity': 50,
            'location': '主楼3层',
            'is_tech_enabled': True,
            'description': '科技法庭，配备高清录播系统'
        },
        {
            'name': '第二法庭',
            'room_type': RoomType.COURTROOM,
            'capacity': 30,
            'location': '主楼3层',
            'is_tech_enabled': True,
            'description': '科技法庭，配备高清录播系统'
        },
        {
            'name': '第三法庭',
            'room_type': RoomType.COURTROOM,
            'capacity': 20,
            'location': '主楼4层',
            'is_tech_enabled': False,
            'description': '普通法庭'
        },
        {
            'name': '合议室1',
            'room_type': RoomType.MEETING_ROOM,
            'capacity': 10,
            'location': '主楼3层',
            'is_tech_enabled': True,
            'description': '法官合议室'
        },
        {
            'name': '合议室2',
            'room_type': RoomType.MEETING_ROOM,
            'capacity': 8,
            'location': '主楼4层',
            'is_tech_enabled': False,
            'description': '法官合议室'
        }
    ]
    
    created_rooms = []
    for data in rooms_data:
        room = Room(
            name=data['name'],
            room_type=data['room_type'],
            capacity=data['capacity'],
            location=data['location'],
            is_tech_enabled=data['is_tech_enabled'],
            description=data['description']
        )
        session.add(room)
        session.flush()
        created_rooms.append(room)
        print(f"创建房间: {room.name} ({room.room_type.value})")
    
    return created_rooms


def create_sample_fees(session, cases):
    from services.fee_service import FeeService
    
    service = FeeService(session)
    
    for case in cases:
        if case.claim_amount > 0:
            estimated = service.calculate_fee(case.claim_amount)
            fee = CourtFee(
                case_id=case.id,
                fee_type='财产案件',
                estimated_amount=estimated,
                frozen_amount=estimated,
                remaining_amount=estimated,
                status=FeeStatus.UNPAID
            )
            session.add(fee)
            session.flush()
            print(f"创建诉讼费记录: 案件 {case.case_number}, 预估金额: {fee.estimated_amount}元")


def create_sample_achievements(session, judge):
    achievements_data = [
        {
            'title': '民间借贷纠纷中利息计算的裁判思路',
            'type': AchievementType.TYPICAL_CASE,
            'content': '在民间借贷纠纷案件中，利息计算是常见的争议焦点之一。本文结合具体案例，分析了利息计算的裁判思路和方法。首先，需要明确借款本金的认定...',
            'keywords': '民间借贷,利息计算,裁判思路'
        },
        {
            'title': '买卖合同纠纷中的违约责任认定',
            'type': AchievementType.JUDGMENT,
            'content': '在买卖合同纠纷中，违约责任的认定是案件审理的关键。本文从违约行为的认定、违约损失的计算等方面进行了分析...',
            'keywords': '买卖合同,违约责任,损失赔偿'
        }
    ]
    
    created_achievements = []
    for data in achievements_data:
        achievement = JudicialAchievement(
            title=data['title'],
            achievement_type=data['type'],
            content=data['content'],
            submitter_id=judge.id,
            status=AchievementStatus.APPROVED,
            keywords=data['keywords'],
            plagiarism_score=15.5,
            is_plagiarized=False,
            plagiarism_check_date=datetime.now()
        )
        session.add(achievement)
        session.flush()
        created_achievements.append(achievement)
        print(f"创建司法成果: {achievement.title}")
    
    return created_achievements


def create_sample_reservations(session, rooms, cases, judge):
    tomorrow = datetime.now() + timedelta(days=1)
    tomorrow_morning = tomorrow.replace(hour=9, minute=0, second=0, microsecond=0)
    tomorrow_afternoon = tomorrow.replace(hour=14, minute=0, second=0, microsecond=0)
    
    reservations_data = [
        {
            'room': rooms[0],
            'case': cases[0] if cases else None,
            'user': judge,
            'start_time': tomorrow_morning,
            'end_time': tomorrow_morning + timedelta(hours=3),
            'purpose': '张三诉李四民间借贷纠纷案庭审',
            'participants': '法官、书记员、原告、被告',
            'status': ReservationStatus.CONFIRMED
        },
        {
            'room': rooms[3],
            'case': None,
            'user': judge,
            'start_time': tomorrow_afternoon,
            'end_time': tomorrow_afternoon + timedelta(hours=2),
            'purpose': '案件合议',
            'participants': '合议庭成员',
            'status': ReservationStatus.PENDING
        }
    ]
    
    created_reservations = []
    for data in reservations_data:
        reservation = RoomReservation(
            room_id=data['room'].id,
            case_id=data['case'].id if data.get('case') else None,
            user_id=data['user'].id,
            start_time=data['start_time'],
            end_time=data['end_time'],
            purpose=data['purpose'],
            participants=data['participants'],
            status=data['status']
        )
        session.add(reservation)
        session.flush()
        created_reservations.append(reservation)
        print(f"创建预约: {data['room'].name} - {data['purpose']}")
    
    return created_reservations


def create_notification_templates(session):
    templates_data = [
        {
            'name': '开庭提醒',
            'type': MessageType.HEARING_REMINDER,
            'subject': '开庭提醒: 案件 {case_number} 将于 {hearing_date} 开庭',
            'content': '尊敬的 {judge_name} 法官：\n\n您承办的案件将于 {hearing_date} 开庭，请提前做好准备。\n\n案件信息：\n- 案号：{case_number}\n- 案件名称：{case_title}\n- 当事人：{parties}\n- 开庭时间：{hearing_date}\n\n请准时参加庭审。',
            'description': '开庭前自动发送给承办法官的提醒消息'
        },
        {
            'name': '审限预警',
            'type': MessageType.DEADLINE_WARNING,
            'subject': '审限预警: 案件 {case_number} 审限剩余 {days_remaining} 天',
            'content': '尊敬的 {judge_name} 法官：\n\n您承办的案件审理期限即将到期，请及时处理。\n\n案件信息：\n- 案号：{case_number}\n- 案件名称：{case_title}\n- 审限截止日期：{deadline}\n- 剩余天数：{days_remaining} 天\n\n请及时办理相关手续。',
            'description': '审限即将到期时发送的预警消息'
        },
        {
            'name': '文书待签',
            'type': MessageType.DOCUMENT_PENDING,
            'subject': '文书待签: 案件 {case_number} 的 {document_type} 等待签署',
            'content': '尊敬的 {user_name}：\n\n您有待签署的法律文书，请及时处理。\n\n案件信息：\n- 案号：{case_number}\n- 案件名称：{case_title}\n- 文书类型：{document_type}\n\n请登录系统查看并签署相关文书。',
            'description': '有待签署的法律文书提醒'
        },
        {
            'name': '审核通过通知',
            'type': MessageType.APPROVAL_NOTICE,
            'subject': '司法成果审核通过: {achievement_title}',
            'content': '尊敬的 {submitter_name}：\n\n您提交的司法成果已通过审核。\n\n成果信息：\n- 成果名称：{achievement_title}\n- 审核人：{reviewer_name}\n- 审核状态：已通过\n- 审核意见：{comments}\n\n感谢您的贡献！',
            'description': '司法成果审核通过时发送给提交人的通知'
        }
    ]
    
    for data in templates_data:
        template = NotificationTemplate(
            name=data['name'],
            message_type=data['type'],
            subject=data['subject'],
            content_template=data['content'],
            description=data['description'],
            is_active=True
        )
        session.add(template)
        session.flush()
        print(f"创建通知模板: {template.name}")


def main():
    print("=" * 60)
    print("法院案件管理系统 - 数据库初始化")
    print("=" * 60)
    
    if len(sys.argv) > 1 and sys.argv[1] == '--drop':
        print("\n警告: 将删除所有现有数据...")
        confirm = input("确认删除? (y/n): ")
        if confirm.lower() == 'y':
            drop_database()
            print("已删除所有数据")
        else:
            print("取消操作")
            return
    
    print("\n初始化数据库...")
    init_database()
    print("数据库表创建完成")
    
    with get_session() as session:
        print("\n创建示例数据...")
        
        admin = create_admin_user(session)
        judge = create_judge_user(session)
        clerk = create_clerk_user(session)
        
        cases = create_sample_cases(session, judge, clerk)
        
        rooms = create_sample_rooms(session)
        
        create_sample_fees(session, cases)
        
        create_sample_achievements(session, judge)
        
        create_sample_reservations(session, rooms, cases, judge)
        
        create_notification_templates(session)
        
        session.commit()
    
    print("\n" + "=" * 60)
    print("初始化完成!")
    print("=" * 60)
    print(f"\n默认用户账号:")
    print(f"  管理员: admin / admin123")
    print(f"  法官: judge1 / judge123")
    print(f"  书记员: clerk1 / clerk123")
    print(f"\nAPI地址: http://{config.HOST}:{config.PORT}")
    print(f"调试模式: {'开启' if config.DEBUG else '关闭'}")


if __name__ == '__main__':
    main()
