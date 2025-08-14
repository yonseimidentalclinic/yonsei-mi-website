from flask import Flask, render_template, url_for, request, redirect, session, flash, jsonify
import firebase_admin
from firebase_admin import credentials, firestore, storage, auth
from datetime import datetime, date
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
import traceback
import re
import os
from dotenv import load_dotenv
from sendgrid import SendGridAPIClient
from sendgrid.helpers.mail import Mail

# --- .env 파일 로드 ---
load_dotenv()

# --- Firebase 초기화 ---
cred = credentials.Certificate("serviceAccountKey.json")
firebase_admin.initialize_app(cred, {
    'storageBucket': 'yonmi-f173f.firebasestorage.app'
})
db = firestore.client()
bucket = storage.bucket()

# --- Flask 앱 생성 및 설정 ---
app = Flask(__name__)
app.secret_key = 'yonsei-michi-dental-clinic-secret-key'

# --- Jinja2 필터 추가 ---
def format_timestamp(ts):
    if isinstance(ts, (int, float)):
        return datetime.fromtimestamp(ts / 1000).strftime('%Y-%m-%d %H:%M')
    return ts
app.jinja_env.filters['timestamp_to_datetime'] = format_timestamp

# --- 기본 진료 시간 목록 ---
DEFAULT_TIME_SLOTS = [
    "10:00", "10:30", "11:00", "11:30", 
    "14:00", "14:30", "15:00", "15:30", 
    "16:00", "16:30", "17:00", "17:30"
]

# --- 네비게이션 메뉴 데이터 생성 함수 ---
def get_nav_links():
    return [
        {'url': url_for('home'), 'text': '홈'},
        {'url': url_for('about'), 'text': '병원소개'},
        {'url': url_for('tour'), 'text': '병원 둘러보기'},
        {'url': url_for('team'), 'text': '의료진소개'},
        {'url': url_for('cases'), 'text': '치료 사례'},
        {'url': url_for('columns'), 'text': '치과 상식'},
        {'url': url_for('videos'), 'text': '영상 갤러리'},
        {'url': url_for('notices'), 'text': '공지사항'},
        {'url': url_for('faq'), 'text': '자주 묻는 질문'},
        {'url': url_for('directions'), 'text': '오시는 길'},
        {'url': url_for('reservation'), 'text': '온라인 예약'},
    ]

# --- 헬퍼 함수 ---
def upload_file_to_storage(file, folder):
    if file and file.filename != '':
        safe_filename = secure_filename(file.filename)
        filename = f"{folder}/{datetime.now().strftime('%Y%m%d%H%M%S')}_{safe_filename}"
        blob = bucket.blob(filename)
        blob.upload_from_string(file.read(), content_type=file.content_type)
        blob.make_public()
        return blob.public_url, filename
    return "", ""

def get_youtube_embed_url(url):
    if not isinstance(url, str): return None
    if "youtu.be/" in url:
        video_id = url.split("youtu.be/")[1].split("?")[0]
        return f"https://www.youtube.com/embed/{video_id}"
    if "youtube.com/watch?v=" in url:
        video_id = url.split("watch?v=")[1].split("&")[0]
        return f"https://www.youtube.com/embed/{video_id}"
    return None

def send_email(to_email, subject, html_content):
    message = Mail(
        from_email=os.environ.get('ADMIN_EMAIL'),
        to_emails=to_email,
        subject=f"[연세미치과] {subject}",
        html_content=html_content)
    try:
        sendgrid_client = SendGridAPIClient(os.environ.get('SENDGRID_API_KEY'))
        response = sendgrid_client.send(message)
        print(f"Email sent to {to_email}, Status Code: {response.status_code}")
        return True
    except Exception as e:
        print(f"Error sending email to {to_email}: {e}")
        return False

# --- 사용자 페이지 경로 ---
@app.route('/')
def home(): 
    try:
        notices_ref = db.collection('notices').order_by('timestamp', direction=firestore.Query.DESCENDING).limit(3).stream()
        latest_notices = []
        for doc in notices_ref:
            notice = doc.to_dict(); notice['id'] = doc.id; latest_notices.append(notice)

        tour_ref = db.collection('hospital_tour').order_by('order').limit(4).stream()
        tour_preview = [doc.to_dict() for doc in tour_ref]
    except Exception as e:
        latest_notices, tour_preview = [], []
    return render_template('index.html', nav_links=get_nav_links(), latest_notices=latest_notices, tour_preview=tour_preview)

@app.route('/about')
def about():
    doc_ref = db.collection('pages').document('about').get()
    page_data = doc_ref.to_dict() if doc_ref.exists else {}
    return render_template('about.html', content=page_data.get('content', ""), image_url=page_data.get('imageUrl'), nav_links=get_nav_links())

@app.route('/tour')
def tour():
    tour_ref = db.collection('hospital_tour').order_by('order').stream()
    tour_list = []
    for doc in tour_ref:
        room = doc.to_dict(); room['id'] = doc.id; tour_list.append(room)
    return render_template('tour.html', tour_list=tour_list, nav_links=get_nav_links())
    
@app.route('/team')
def team():
    doc_ref = db.collection('pages').document('team').get()
    page_data = doc_ref.to_dict() if doc_ref.exists else {}
    return render_template('team.html', content=page_data.get('content', ""), image_url=page_data.get('imageUrl'), nav_links=get_nav_links())

@app.route('/cases')
def cases():
    cases_ref = db.collection('cases').order_by('timestamp', direction=firestore.Query.DESCENDING).stream()
    case_list = []
    for doc in cases_ref:
        case = doc.to_dict(); case['id'] = doc.id; case_list.append(case)
    return render_template('cases.html', cases=case_list, nav_links=get_nav_links())

@app.route('/columns')
def columns():
    columns_ref = db.collection('columns').order_by('timestamp', direction=firestore.Query.DESCENDING).stream()
    column_list = []
    for doc in columns_ref:
        column = doc.to_dict(); column['id'] = doc.id; column_list.append(column)
    return render_template('columns.html', columns=column_list, nav_links=get_nav_links())

@app.route('/columns/<column_id>')
def column_detail(column_id):
    column_ref = db.collection('columns').document(column_id).get()
    if column_ref.exists:
        return render_template('column_detail.html', column=column_ref.to_dict(), nav_links=get_nav_links())
    return redirect(url_for('columns'))

@app.route('/videos')
def videos():
    videos_ref = db.collection('videos').order_by('order').stream()
    video_list = []
    for doc in videos_ref:
        video = doc.to_dict()
        video['embed_url'] = get_youtube_embed_url(video.get('youtube_url', ''))
        video_list.append(video)
    return render_template('videos.html', videos=video_list, nav_links=get_nav_links())

@app.route('/faq')
def faq():
    faq_ref = db.collection('faq').order_by('order').stream()
    faq_list = []
    for doc in faq_ref:
        faq = doc.to_dict(); faq['id'] = doc.id; faq_list.append(faq)
    return render_template('faq.html', faqs=faq_list, nav_links=get_nav_links())

@app.route('/notices')
def notices():
    notices_ref = db.collection('notices').order_by('timestamp', direction=firestore.Query.DESCENDING).stream()
    notices_list = []
    for doc in notices_ref:
        notice = doc.to_dict(); notice['id'] = doc.id; notices_list.append(notice)
    return render_template('notices.html', notices=notices_list, nav_links=get_nav_links())

@app.route('/notices/<notice_id>')
def notice_detail(notice_id):
    notice_ref = db.collection('notices').document(notice_id).get()
    if notice_ref.exists:
        return render_template('notice_detail.html', notice=notice_ref.to_dict(), nav_links=get_nav_links())
    return redirect(url_for('notices'))

@app.route('/directions')
def directions():
    google_maps_api_key = "AIzaSyDvmFd5SQQ8UOE5Fgf2BB4XXedktxbZ7FU"
    return render_template('directions.html', api_key=google_maps_api_key, nav_links=get_nav_links())

@app.route('/reservation', methods=['GET', 'POST'])
def reservation():
    if request.method == 'POST':
        try:
            res_date = request.form['reservation_date']
            res_time = request.form['reservation_time']
            
            @firestore.transactional
            def process_reservation(transaction, schedule_ref, reservations_col):
                schedule_snapshot = schedule_ref.get(transaction=transaction)
                schedule_data = schedule_snapshot.to_dict() if schedule_snapshot.exists else {}
                
                if schedule_data.get(res_time, 'open') != 'open':
                    raise Exception("이미 예약이 마감된 시간입니다.")

                reservation_data = {
                    'name': request.form['name'], 'phone': request.form['phone'], 'email': request.form.get('email'),
                    'reservation_date': res_date, 'reservation_time': res_time,
                    'service': request.form['service'], 'notes': request.form.get('notes', ''),
                    'status': '요청됨', 'timestamp': datetime.now()
                }
                if 'user_uid' in session:
                    reservation_data['user_uid'] = session['user_uid']

                reservations_col.add(reservation_data)
                transaction.update(schedule_ref, {res_time: 'full'})
                
                email_html = render_template('email/new_reservation_admin.html', data=reservation_data)
                send_email(os.environ.get('ADMIN_EMAIL'), "새로운 온라인 예약이 접수되었습니다.", email_html)

            schedule_ref = db.collection('schedule').document(res_date)
            reservations_col = db.collection('reservations')
            transaction = db.transaction()
            process_reservation(transaction, schedule_ref, reservations_col)
            
            return redirect(url_for('reservation_success'))
        except Exception as e:
            flash(str(e), "danger")

    today = date.today().isoformat()
    return render_template('reservation.html', nav_links=get_nav_links(), today=today)

@app.route('/reservation/success')
def reservation_success():
    return render_template('reservation_success.html', nav_links=get_nav_links())

@app.route('/api/available_slots/<res_date>')
def get_available_slots(res_date):
    try:
        schedule_ref = db.collection('schedule').document(res_date)
        schedule_doc = schedule_ref.get()
        
        if not schedule_doc.exists:
            return jsonify({time: 'open' for time in DEFAULT_TIME_SLOTS})
        
        schedule_data = schedule_doc.to_dict()
        slots_to_return = {time: schedule_data.get(time, 'open') for time in DEFAULT_TIME_SLOTS}
        return jsonify(slots_to_return)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/search')
def search():
    query = request.args.get('q', '').strip()
    results = []
    if not query:
        flash("검색어를 입력해주세요.", "warning")
        return redirect(request.referrer or url_for('home'))

    notices_ref = db.collection('notices').stream()
    for doc in notices_ref:
        notice = doc.to_dict()
        if query.lower() in notice.get('title', '').lower() or query.lower() in notice.get('content', '').lower():
            results.append({'type': '공지사항', 'title': notice.get('title'), 'url': url_for('notice_detail', notice_id=doc.id), 'content': notice.get('content', '')[:100] + '...'})

    columns_ref = db.collection('columns').stream()
    for doc in columns_ref:
        column = doc.to_dict()
        if query.lower() in column.get('title', '').lower() or query.lower() in column.get('content', '').lower():
            results.append({'type': '치과 상식', 'title': column.get('title'), 'url': url_for('column_detail', column_id=doc.id), 'content': column.get('content', '')[:100] + '...'})
            
    faq_ref = db.collection('faq').stream()
    for doc in faq_ref:
        faq = doc.to_dict()
        if query.lower() in faq.get('question', '').lower() or query.lower() in faq.get('answer', '').lower():
            results.append({'type': '자주 묻는 질문', 'title': faq.get('question'), 'url': url_for('faq'), 'content': faq.get('answer', '')[:100] + '...'})

    return render_template('search_results.html', query=query, results=results, nav_links=get_nav_links())

# --- 사용자 인증 및 마이페이지 ---
@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']
        try:
            user = auth.create_user(email=email, password=password)
            db.collection('users').document(user.uid).set({'email': user.email, 'created_at': datetime.now()})
            flash('회원가입이 완료되었습니다. 로그인해주세요.', 'success')
            return redirect(url_for('login'))
        except Exception as e:
            flash('이미 가입된 이메일이거나 오류가 발생했습니다.', 'error')
    return render_template('signup.html', nav_links=get_nav_links())

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']
        try:
            user = auth.get_user_by_email(email)
            session['user_email'] = user.email
            session['user_uid'] = user.uid
            return redirect(url_for('home'))
        except Exception as e:
            flash('이메일 또는 비밀번호가 올바르지 않습니다.', 'error')
    return render_template('login.html', nav_links=get_nav_links())

@app.route('/logout')
def logout():
    session.pop('user_email', None)
    session.pop('user_uid', None)
    return redirect(url_for('home'))

@app.route('/reset_password', methods=['GET', 'POST'])
def reset_password():
    if request.method == 'POST':
        email = request.form['email']
        try:
            auth.send_password_reset_email(email)
            flash(f"{email} 주소로 비밀번호 재설정 링크를 보냈습니다. 이메일을 확인해주세요.", "success")
            return redirect(url_for('login'))
        except auth.UserNotFoundError:
            flash("가입되지 않은 이메일 주소입니다.", "error")
        except Exception as e:
            flash("오류가 발생했습니다. 잠시 후 다시 시도해주세요.", "danger")
    return render_template('reset_password.html', nav_links=get_nav_links())

@app.route('/mypage')
def mypage():
    if 'user_uid' not in session:
        flash("로그인이 필요한 서비스입니다.", "warning")
        return redirect(url_for('login'))
    
    consult_ref = db.collection('consultations').where('user_uid', '==', session['user_uid']).order_by('timestamp', direction=firestore.Query.DESCENDING).stream()
    consult_list = []
    for doc in consult_ref:
        consult = doc.to_dict(); consult['id'] = doc.id; consult_list.append(consult)
    
    reservations_ref = db.collection('reservations').where('user_uid', '==', session['user_uid']).order_by('reservation_date', direction=firestore.Query.DESCENDING).stream()
    reservation_list = []
    for doc in reservations_ref:
        reservation = doc.to_dict(); reservation['id'] = doc.id; reservation_list.append(reservation)
        
    return render_template('mypage.html', consultations=consult_list, reservations=reservation_list, nav_links=get_nav_links())

@app.route('/consultations/new', methods=['GET', 'POST'])
def new_consultation():
    if 'user_uid' not in session: return redirect(url_for('login'))
    
    if request.method == 'POST':
        db.collection('consultations').add({
            'title': request.form['title'], 'question': request.form['question'],
            'user_uid': session['user_uid'], 'user_email': session['user_email'],
            'timestamp': datetime.now(), 'status': '답변대기', 'answer': ''
        })
        flash("상담 내용이 접수되었습니다.", "success")
        return redirect(url_for('mypage'))
        
    return render_template('consultation_form.html', nav_links=get_nav_links())

# --- 관리자 페이지 경로 ---
@app.route('/admin/login', methods=['GET', 'POST'])
def admin_login():
    if request.method == 'POST':
        if request.form['username'] == 'admin' and request.form['password'] == '1234':
            session['logged_in'] = True
            return redirect(url_for('admin_home'))
        else:
            flash('아이디 또는 비밀번호가 올바르지 않습니다.', 'error')
    return render_template('admin_login.html')

@app.route('/admin/logout')
def admin_logout():
    session.pop('logged_in', None)
    return redirect(url_for('home'))

@app.route('/admin')
def admin_home():
    if not session.get('logged_in'): return redirect(url_for('admin_login'))
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/dashboard')
def admin_dashboard():
    if not session.get('logged_in'): return redirect(url_for('admin_login'))
    today_str = date.today().isoformat()
    reservations_ref = db.collection('reservations').where('reservation_date', '==', today_str).stream()
    todays_reservations = [doc.to_dict() for doc in reservations_ref]
    consultations_ref = db.collection('consultations').where('status', '==', '답변대기').stream()
    pending_consultations = []
    for doc in consultations_ref:
        consult = doc.to_dict(); consult['id'] = doc.id; pending_consultations.append(consult)
    return render_template('admin_dashboard.html', 
                           todays_reservations=todays_reservations,
                           pending_consultations=pending_consultations)

@app.route('/admin/users')
def admin_users():
    if not session.get('logged_in'): return redirect(url_for('admin_login'))
    users_list = []
    try:
        for user in auth.list_users().iterate_all():
            users_list.append({
                'uid': user.uid, 'email': user.email,
                'created_at': user.user_metadata.creation_timestamp
            })
    except Exception as e:
        flash(f"회원 목록을 불러오는 중 오류가 발생했습니다: {e}", "danger")
    return render_template('admin_users.html', users=users_list)

@app.route('/admin/users/delete/<user_uid>')
def delete_user(user_uid):
    if not session.get('logged_in'): return redirect(url_for('admin_login'))
    try:
        auth.delete_user(user_uid)
        db.collection('users').document(user_uid).delete()
        flash("회원이 성공적으로 삭제되었습니다.", "success")
    except Exception as e:
        flash(f"회원 삭제 중 오류가 발생했습니다: {e}", "danger")
    return redirect(url_for('admin_users'))

@app.route('/admin/schedule', methods=['GET'])
def admin_schedule():
    if not session.get('logged_in'): return redirect(url_for('admin_login'))
    today = date.today().isoformat()
    return render_template('admin_schedule.html', today=today)

@app.route('/admin/schedule/update', methods=['POST'])
def update_schedule():
    if not session.get('logged_in'): return jsonify({"error": "Unauthorized"}), 403
    try:
        data = request.json
        db.collection('schedule').document(data.get('date')).set({data.get('time'): data.get('status')}, merge=True)
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500

@app.route('/admin/reservations')
def admin_reservations():
    if not session.get('logged_in'): return redirect(url_for('admin_login'))
    reservations_ref = db.collection('reservations').order_by('reservation_date', direction=firestore.Query.DESCENDING).stream()
    reservation_list = []
    for doc in reservations_ref:
        reservation = doc.to_dict(); reservation['id'] = doc.id; reservation_list.append(reservation)
    return render_template('admin_reservations.html', reservations=reservation_list)

@app.route('/admin/reservations/update_status/<reservation_id>', methods=['POST'])
def update_reservation_status(reservation_id):
    if not session.get('logged_in'): return redirect(url_for('admin_login'))
    new_status = request.form['status']
    reservation_ref = db.collection('reservations').document(reservation_id)
    
    if new_status == '확정됨':
        reservation_data = reservation_ref.get().to_dict()
        if reservation_data and reservation_data.get('email'):
            email_html = render_template('email/reservation_confirmed_patient.html', data=reservation_data)
            send_email(reservation_data['email'], "예약이 확정되었습니다.", email_html)

    reservation_ref.update({'status': new_status})
    return redirect(url_for('admin_reservations'))

@app.route('/admin/reservations/delete/<reservation_id>')
def delete_reservation(reservation_id):
    if not session.get('logged_in'): return redirect(url_for('admin_login'))
    db.collection('reservations').document(reservation_id).delete()
    flash("예약 정보가 삭제되었습니다.", "success")
    return redirect(url_for('admin_reservations'))

@app.route('/admin/consultations')
def admin_consultations():
    if not session.get('logged_in'): return redirect(url_for('admin_login'))
    consult_ref = db.collection('consultations').order_by('timestamp', direction=firestore.Query.DESCENDING).stream()
    consult_list = []
    for doc in consult_ref:
        consult = doc.to_dict(); consult['id'] = doc.id; consult_list.append(consult)
    return render_template('admin_consultations.html', consultations=consult_list)

@app.route('/admin/consultations/reply/<consult_id>', methods=['POST'])
def reply_consultation(consult_id):
    if not session.get('logged_in'): return redirect(url_for('admin_login'))
    consult_ref = db.collection('consultations').document(consult_id)
    consult_data = consult_ref.get().to_dict()
    if consult_data and consult_data.get('user_email'):
        answer_text = request.form['answer']
        email_html = render_template('email/consultation_reply_patient.html', data=consult_data, answer=answer_text)
        send_email(consult_data['user_email'], "1:1 상담에 답변이 등록되었습니다.", email_html)

    consult_ref.update({'answer': answer_text, 'status': '답변완료'})
    flash("답변이 등록되었습니다.", "success")
    return redirect(url_for('admin_consultations'))

@app.route('/admin/cases')
def admin_cases():
    if not session.get('logged_in'): return redirect(url_for('admin_login'))
    cases_ref = db.collection('cases').order_by('timestamp', direction=firestore.Query.DESCENDING).stream()
    case_list = []
    for doc in cases_ref:
        case = doc.to_dict(); case['id'] = doc.id; case_list.append(case)
    return render_template('admin_cases.html', cases=case_list)

@app.route('/admin/cases/add', methods=['POST'])
def add_case():
    if not session.get('logged_in'): return redirect(url_for('admin_login'))
    try:
        before_url, before_path = upload_file_to_storage(request.files.get('before_image'), 'cases')
        after_url, after_path = upload_file_to_storage(request.files.get('after_image'), 'cases')
        
        db.collection('cases').add({
            'title': request.form['title'], 'description': request.form['description'],
            'before_image_url': before_url, 'before_image_path': before_path,
            'after_image_url': after_url, 'after_image_path': after_path,
            'timestamp': datetime.now()
        })
        flash("새 치료 사례가 등록되었습니다.", "success")
    except Exception as e:
        flash("등록 중 오류가 발생했습니다.", "danger")
    return redirect(url_for('admin_cases'))

@app.route('/admin/cases/edit/<case_id>', methods=['GET', 'POST'])
def edit_case(case_id):
    if not session.get('logged_in'): return redirect(url_for('admin_login'))
    case_ref = db.collection('cases').document(case_id)
    if request.method == 'POST':
        try:
            old_data = case_ref.get().to_dict() or {}
            before_url, before_path = old_data.get('before_image_url', ''), old_data.get('before_image_path', '')
            after_url, after_path = old_data.get('after_image_url', ''), old_data.get('after_image_path', '')

            if 'before_image' in request.files and request.files['before_image'].filename != '':
                if before_path: bucket.blob(before_path).delete()
                before_url, before_path = upload_file_to_storage(request.files['before_image'], 'cases')

            if 'after_image' in request.files and request.files['after_image'].filename != '':
                if after_path: bucket.blob(after_path).delete()
                after_url, after_path = upload_file_to_storage(request.files['after_image'], 'cases')

            case_ref.update({
                'title': request.form['title'], 'description': request.form['description'],
                'before_image_url': before_url, 'before_image_path': before_path,
                'after_image_url': after_url, 'after_image_path': after_path
            })
            flash("치료 사례가 수정되었습니다.", "success")
            return redirect(url_for('admin_cases'))
        except Exception as e:
            flash("수정 중 오류가 발생했습니다.", "danger")
    
    case_data = case_ref.get().to_dict()
    case_data['id'] = case_id
    return render_template('admin_case_edit.html', case=case_data)

@app.route('/admin/cases/delete/<case_id>')
def delete_case(case_id):
    if not session.get('logged_in'): return redirect(url_for('admin_login'))
    try:
        case_ref = db.collection('cases').document(case_id)
        case_data = case_ref.get().to_dict()
        if case_data:
            if case_data.get('before_image_path'): bucket.blob(case_data['before_image_path']).delete()
            if case_data.get('after_image_path'): bucket.blob(case_data['after_image_path']).delete()
        case_ref.delete()
        flash("치료 사례가 삭제되었습니다.", "success")
    except Exception as e:
        flash("삭제 중 오류가 발생했습니다.", "danger")
    return redirect(url_for('admin_cases'))

@app.route('/admin/columns')
def admin_columns():
    if not session.get('logged_in'): return redirect(url_for('admin_login'))
    columns_ref = db.collection('columns').order_by('timestamp', direction=firestore.Query.DESCENDING).stream()
    column_list = []
    for doc in columns_ref:
        column = doc.to_dict(); column['id'] = doc.id; column_list.append(column)
    return render_template('admin_columns.html', columns=column_list)

@app.route('/admin/columns/new', methods=['GET', 'POST'])
def new_column():
    if not session.get('logged_in'): return redirect(url_for('admin_login'))
    if request.method == 'POST':
        try:
            image_url, image_path = upload_file_to_storage(request.files.get('image'), 'columns')
            db.collection('columns').add({
                'title': request.form['title'], 'content': request.form['content'],
                'author': request.form.get('author', '연세미치과'),
                'imageUrl': image_url, 'imagePath': image_path,
                'timestamp': datetime.now()
            })
            flash("새 칼럼이 등록되었습니다.", "success")
            return redirect(url_for('admin_columns'))
        except Exception as e:
            flash("등록 중 오류가 발생했습니다.", "danger")
    return render_template('admin_column_form.html', form_action='new', column={})

@app.route('/admin/columns/edit/<column_id>', methods=['GET', 'POST'])
def edit_column(column_id):
    if not session.get('logged_in'): return redirect(url_for('admin_login'))
    column_ref = db.collection('columns').document(column_id)
    if request.method == 'POST':
        try:
            old_data = column_ref.get().to_dict() or {}
            image_url, image_path = old_data.get('imageUrl', ''), old_data.get('imagePath', '')
            if request.form.get('delete_image'):
                if image_path: bucket.blob(image_path).delete()
                image_url, image_path = "", ""
            if 'image' in request.files and request.files['image'].filename != '':
                if image_path: bucket.blob(image_path).delete()
                image_url, image_path = upload_file_to_storage(request.files['image'], 'columns')
            
            column_ref.update({
                'title': request.form['title'], 'content': request.form['content'],
                'author': request.form.get('author', '연세미치과'),
                'imageUrl': image_url, 'imagePath': image_path
            })
            flash("칼럼이 수정되었습니다.", "success")
            return redirect(url_for('admin_columns'))
        except Exception as e:
            flash("수정 중 오류가 발생했습니다.", "danger")
    
    column_data = column_ref.get().to_dict()
    column_data['id'] = column_id
    return render_template('admin_column_form.html', form_action='edit', column=column_data)

@app.route('/admin/columns/delete/<column_id>')
def delete_column(column_id):
    if not session.get('logged_in'): return redirect(url_for('admin_login'))
    try:
        column_ref = db.collection('columns').document(column_id)
        column_data = column_ref.get().to_dict()
        if column_data and column_data.get('imagePath'):
            bucket.blob(column_data['imagePath']).delete()
        column_ref.delete()
        flash("칼럼이 삭제되었습니다.", "success")
    except Exception as e:
        flash("삭제 중 오류가 발생했습니다.", "danger")
    return redirect(url_for('admin_columns'))

@app.route('/admin/videos', methods=['GET', 'POST'])
def admin_videos():
    if not session.get('logged_in'): return redirect(url_for('admin_login'))
    if request.method == 'POST':
        try:
            embed_url = get_youtube_embed_url(request.form['youtube_url'])
            if not embed_url:
                flash("유효하지 않은 유튜브 URL입니다.", "danger")
            else:
                db.collection('videos').add({
                    'title': request.form['title'],
                    'description': request.form['description'],
                    'youtube_url': request.form['youtube_url'],
                    'order': int(request.form.get('order', 99))
                })
                flash("새 영상이 추가되었습니다.", "success")
        except Exception as e:
            flash("추가 중 오류가 발생했습니다.", "danger")
        return redirect(url_for('admin_videos'))
        
    videos_ref = db.collection('videos').order_by('order').stream()
    video_list = []
    for doc in videos_ref:
        video = doc.to_dict(); video['id'] = doc.id; video_list.append(video)
    return render_template('admin_videos.html', videos=video_list)

@app.route('/admin/videos/delete/<video_id>')
def delete_video(video_id):
    if not session.get('logged_in'): return redirect(url_for('admin_login'))
    try:
        db.collection('videos').document(video_id).delete()
        flash("영상이 삭제되었습니다.", "success")
    except Exception as e:
        flash("삭제 중 오류가 발생했습니다.", "danger")
    return redirect(url_for('admin_videos'))

@app.route('/admin/faq')
def admin_faq():
    if not session.get('logged_in'): return redirect(url_for('admin_login'))
    faq_ref = db.collection('faq').order_by('order').stream()
    faq_list = []
    for doc in faq_ref:
        faq = doc.to_dict(); faq['id'] = doc.id; faq_list.append(faq)
    return render_template('admin_faq.html', faqs=faq_list)

@app.route('/admin/faq/add', methods=['POST'])
def add_faq():
    if not session.get('logged_in'): return redirect(url_for('admin_login'))
    try:
        db.collection('faq').add({
            'question': request.form['question'], 'answer': request.form['answer'],
            'order': int(request.form.get('order', 99))
        })
        flash("새 FAQ가 추가되었습니다.", "success")
    except Exception as e:
        flash("추가 중 오류가 발생했습니다.", "danger")
    return redirect(url_for('admin_faq'))

@app.route('/admin/faq/edit/<faq_id>', methods=['GET', 'POST'])
def edit_faq(faq_id):
    if not session.get('logged_in'): return redirect(url_for('admin_login'))
    faq_ref = db.collection('faq').document(faq_id)
    if request.method == 'POST':
        try:
            faq_ref.update({
                'question': request.form['question'], 'answer': request.form['answer'],
                'order': int(request.form.get('order', 99))
            })
            flash("FAQ가 수정되었습니다.", "success")
            return redirect(url_for('admin_faq'))
        except Exception as e:
            flash("수정 중 오류가 발생했습니다.", "danger")

    faq_data = faq_ref.get().to_dict()
    faq_data['id'] = faq_id
    return render_template('admin_faq_edit.html', faq=faq_data)

@app.route('/admin/faq/delete/<faq_id>')
def delete_faq(faq_id):
    if not session.get('logged_in'): return redirect(url_for('admin_login'))
    try:
        db.collection('faq').document(faq_id).delete()
        flash("FAQ가 삭제되었습니다.", "success")
    except Exception as e:
        flash("삭제 중 오류가 발생했습니다.", "danger")
    return redirect(url_for('admin_faq'))

@app.route('/admin/notices')
def admin_notices():
    if not session.get('logged_in'): return redirect(url_for('admin_login'))
    notices_stream = db.collection('notices').order_by('timestamp', direction=firestore.Query.DESCENDING).stream()
    notices_list = []
    for doc in notices_stream:
        notice = doc.to_dict(); notice['id'] = doc.id; notices_list.append(notice)
    return render_template('admin_notices.html', notices=notices_list)

@app.route('/admin/notices/add', methods=['POST'])
def add_notice():
    if not session.get('logged_in'): return redirect(url_for('admin_login'))
    try:
        image_url, image_path = upload_file_to_storage(request.files.get('image'), 'notices')
        db.collection('notices').add({
            'title': request.form['title'], 'content': request.form['content'], 
            'timestamp': datetime.now(), 'imageUrl': image_url, 'imagePath': image_path
        })
        flash("새 공지사항이 등록되었습니다.", "success")
    except Exception as e:
        flash("오류가 발생했습니다.", "danger")
    return redirect(url_for('admin_notices'))

@app.route('/admin/notices/edit/<notice_id>', methods=['GET', 'POST'])
def edit_notice(notice_id):
    if not session.get('logged_in'): return redirect(url_for('admin_login'))
    notice_ref = db.collection('notices').document(notice_id)
    if request.method == 'POST':
        try:
            old_data = notice_ref.get().to_dict() or {}
            image_url, image_path = old_data.get('imageUrl', ''), old_data.get('imagePath', '')
            if request.form.get('delete_image'):
                if image_path: bucket.blob(image_path).delete()
                image_url, image_path = "", ""
            if 'image' in request.files and request.files['image'].filename != '':
                if image_path: bucket.blob(image_path).delete()
                image_url, image_path = upload_file_to_storage(request.files['image'], 'notices')
            notice_ref.update({
                'title': request.form['title'], 'content': request.form['content'],
                'imageUrl': image_url, 'imagePath': image_path
            })
            flash("공지사항이 수정되었습니다.", "success")
            return redirect(url_for('admin_notices'))
        except Exception as e:
            flash("수정 중 오류가 발생했습니다.", "danger")
            return redirect(url_for('edit_notice', notice_id=notice_id))
    notice = notice_ref.get().to_dict()
    if not notice: return redirect(url_for('admin_notices'))
    notice['id'] = notice_id
    return render_template('admin_notice_edit.html', notice=notice)

@app.route('/admin/notices/delete/<notice_id>')
def delete_notice(notice_id):
    if not session.get('logged_in'): return redirect(url_for('admin_login'))
    try:
        notice_ref = db.collection('notices').document(notice_id)
        notice_data = notice_ref.get().to_dict()
        if notice_data and notice_data.get('imagePath'):
            bucket.blob(notice_data['imagePath']).delete()
        notice_ref.delete()
        flash("공지사항이 삭제되었습니다.", "success")
    except Exception as e:
        flash("삭제 중 오류가 발생했습니다.", "danger")
    return redirect(url_for('admin_notices'))

@app.route('/admin/pages')
def admin_pages():
    if not session.get('logged_in'): return redirect(url_for('admin_login'))
    return render_template('admin_pages.html')

@app.route('/admin/pages/edit/<page_name>', methods=['GET', 'POST'])
def edit_page(page_name):
    if not session.get('logged_in'): return redirect(url_for('admin_login'))
    page_ref = db.collection('pages').document(page_name)
    if request.method == 'POST':
        try:
            old_data = page_ref.get().to_dict() or {}
            image_url, image_path = old_data.get('imageUrl', ''), old_data.get('imagePath', '')
            if request.form.get('delete_image'):
                if image_path: bucket.blob(image_path).delete()
                image_url, image_path = "", ""
            if 'image' in request.files and request.files['image'].filename != '':
                if image_path: bucket.blob(image_path).delete()
                image_url, image_path = upload_file_to_storage(request.files['image'], 'pages')
            page_ref.set({
                'content': request.form['content'], 'imageUrl': image_url, 'imagePath': image_path
            })
            flash(f"페이지가 성공적으로 저장되었습니다.", "success")
            return redirect(url_for('admin_pages'))
        except Exception as e:
            flash("페이지 저장 중 오류가 발생했습니다.", "danger")
            return redirect(url_for('edit_page', page_name=page_name))
    page_data = (page_ref.get()).to_dict() if page_ref.get().exists else {}
    page_titles = {'about': '병원 소개', 'team': '의료진 소개'}
    return render_template('admin_page_edit.html', 
                           page_name=page_name, page_title=page_titles.get(page_name, '페이지'),
                           page_content=page_data.get('content', ''), image_url=page_data.get('imageUrl', ''))

@app.route('/admin/tour')
def admin_tour():
    if not session.get('logged_in'): return redirect(url_for('admin_login'))
    tour_ref = db.collection('hospital_tour').order_by('order').stream()
    tour_list = []
    for doc in tour_ref:
        room = doc.to_dict(); room['id'] = doc.id; tour_list.append(room)
    return render_template('admin_tour.html', tour_list=tour_list)

@app.route('/admin/tour/add', methods=['POST'])
def add_tour_room():
    if not session.get('logged_in'): return redirect(url_for('admin_login'))
    try:
        image_url, image_path = upload_file_to_storage(request.files.get('image'), 'tour_images')
        db.collection('hospital_tour').add({
            'name': request.form['name'], 'description': request.form['description'],
            'order': int(request.form['order']), 'imageUrl': image_url, 'imagePath': image_path
        })
        flash("새 공간이 추가되었습니다.", "success")
    except Exception as e:
        flash("오류가 발생했습니다.", "danger")
    return redirect(url_for('admin_tour'))

@app.route('/admin/tour/edit/<room_id>', methods=['GET', 'POST'])
def edit_tour_room(room_id):
    if not session.get('logged_in'): return redirect(url_for('admin_login'))
    room_ref = db.collection('hospital_tour').document(room_id)
    if request.method == 'POST':
        try:
            old_data = room_ref.get().to_dict() or {}
            image_url, image_path = old_data.get('imageUrl', ''), old_data.get('imagePath', '')
            if request.form.get('delete_image'):
                if image_path: bucket.blob(image_path).delete()
                image_url, image_path = "", ""
            if 'image' in request.files and request.files['image'].filename != '':
                if image_path: bucket.blob(image_path).delete()
                image_url, image_path = upload_file_to_storage(request.files['image'], 'tour_images')
            room_ref.update({
                'name': request.form['name'], 'description': request.form['description'],
                'order': int(request.form['order']), 'imageUrl': image_url, 'imagePath': image_path
            })
            flash("공간 정보가 수정되었습니다.", "success")
            return redirect(url_for('admin_tour'))
        except Exception as e:
            flash("수정 중 오류가 발생했습니다.", "danger")
            return redirect(url_for('edit_tour_room', room_id=room_id))
    room = room_ref.get().to_dict()
    if not room: return redirect(url_for('admin_tour'))
    room['id'] = room_id
    return render_template('admin_tour_edit.html', room=room)

@app.route('/admin/tour/delete/<room_id>')
def delete_tour_room(room_id):
    if not session.get('logged_in'): return redirect(url_for('admin_login'))
    try:
        room_ref = db.collection('hospital_tour').document(room_id)
        room_data = room_ref.get().to_dict()
        if room_data and room_data.get('imagePath'):
            bucket.blob(room_data['imagePath']).delete()
        room_ref.delete()
        flash("공간 정보가 삭제되었습니다.", "success")
    except Exception as e:
        flash("삭제 중 오류가 발생했습니다.", "danger")
    return redirect(url_for('admin_tour'))

# --- 로컬 개발 환경 실행을 위한 코드 ---
if __name__ == '__main__':
    app.run(debug=True)
