"""
URL Shortener with Link Intelligence Layer
===========================================
A feature-rich URL shortener with:
- Conditional redirects (device, geo, time, referrer based)
- Real-time analytics
- Click tracking with device/browser/location detection
- Link expiry (time-based and click-based)
- Password protection
- QR code generation
- Anomaly detection
"""

import os
import json
import qrcode
from datetime import datetime, timedelta
from functools import wraps

from flask import (
    Flask, request, redirect, render_template, url_for,
    jsonify, flash, session, send_from_directory
)
from werkzeug.security import generate_password_hash, check_password_hash

from models.link import db, Link, Click, RedirectRule
from services.shortener import URLShortener
from services.redirect_engine import RedirectEngine
from services.analytics import AnalyticsService

# Initialize Flask app
app = Flask(__name__)

# Configuration
app.config.update(
    SECRET_KEY=os.environ.get('SECRET_KEY', 'dev-secret-key-change-in-production'),
    SQLALCHEMY_DATABASE_URI=os.environ.get('DATABASE_URL', 'sqlite:///url_shortener.db'),
    SQLALCHEMY_TRACK_MODIFICATIONS=False,
    BASE_URL=os.environ.get('BASE_URL', 'http://localhost:5000'),
    SHORT_CODE_LENGTH=int(os.environ.get('SHORT_CODE_LENGTH', '6')),
    MAX_REDIRECT_RULES_PER_LINK=int(os.environ.get('MAX_REDIRECT_RULES', '10'))
)

# Initialize database
db.init_app(app)

# Initialize services
shortener = URLShortener(app)
redirect_engine = RedirectEngine(app)
analytics = AnalyticsService(app)


# ==================== Helper Functions ====================

def require_api_key(f):
    """Decorator to require API key for API endpoints"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        api_key = request.headers.get('X-API-Key') or request.args.get('api_key')
        valid_key = app.config.get('API_KEY')
        
        if valid_key and api_key != valid_key:
            return jsonify({'error': 'Invalid or missing API key'}), 401
        
        return f(*args, **kwargs)
    return decorated_function


def get_client_ip():
    """Get client IP address, considering proxies"""
    if request.headers.get('X-Forwarded-For'):
        return request.headers.get('X-Forwarded-For').split(',')[0].strip()
    return request.remote_addr


# ==================== Web Routes ====================

@app.route('/')
def index():
    """Home page with link creation form"""
    return render_template('index.html')


@app.route('/create', methods=['GET', 'POST'])
def create_link():
    """Create a new shortened link"""
    if request.method == 'GET':
        return render_template('create.html')
    
    # Get form data
    url = request.form.get('url', '').strip()
    custom_alias = request.form.get('alias', '').strip() or None
    title = request.form.get('title', '').strip() or None
    description = request.form.get('description', '').strip() or None
    password = request.form.get('password', '').strip() or None
    
    # Expiry settings
    expires_at = None
    expiry_type = request.form.get('expiry_type')
    if expiry_type == 'date':
        expiry_date = request.form.get('expiry_date')
        expiry_time = request.form.get('expiry_time', '23:59')
        if expiry_date:
            expires_at = datetime.strptime(f"{expiry_date} {expiry_time}", "%Y-%m-%d %H:%M")
    elif expiry_type == 'hours':
        hours = int(request.form.get('expiry_hours', 24))
        expires_at = datetime.utcnow() + timedelta(hours=hours)
    
    click_limit = None
    if request.form.get('click_limit'):
        try:
            click_limit = int(request.form.get('click_limit'))
        except ValueError:
            flash('Invalid click limit value', 'error')
    
    # Hash password if provided
    hashed_password = None
    if password:
        hashed_password = generate_password_hash(password)
    
    # Create the link
    link, error = shortener.create_link(
        url=url,
        custom_alias=custom_alias,
        title=title,
        description=description,
        expires_at=expires_at,
        click_limit=click_limit,
        password=hashed_password
    )
    
    if error:
        flash(error, 'error')
        return render_template('create.html', 
                             url=url, 
                             custom_alias=custom_alias,
                             title=title,
                             description=description)
    
    # Generate QR code
    qr_path = generate_qr_code(link)
    
    flash('Link created successfully!', 'success')
    return render_template('link_created.html', link=link, qr_path=qr_path)


def generate_qr_code(link):
    """Generate QR code for a link"""
    try:
        short_url = shortener.get_short_url(link.short_code)
        qr_dir = os.path.join(app.root_path, 'static', 'qr')
        os.makedirs(qr_dir, exist_ok=True)
        
        filename = f"qr_{link.short_code}.png"
        filepath = os.path.join(qr_dir, filename)
        
        img = qrcode.make(short_url)
        img.save(filepath)
        
        return f"static/qr/{filename}"
    except Exception as e:
        app.logger.error(f"Failed to generate QR code: {e}")
        return None


@app.route('/<short_code>')
def redirect_to_url(short_code):
    """Handle redirect for a short code"""
    # Check for password protection
    link = shortener.get_link(short_code)
    
    if not link:
        return render_template('error.html', 
                             error="Link not found", 
                             message="The requested short link does not exist."), 404
    
    # Check password
    if link.password:
        session_key = f"link_{link.id}_authenticated"
        if not session.get(session_key):
            if request.args.get('password'):
                # Verify password
                if check_password_hash(link.password, request.args.get('password')):
                    session[session_key] = True
                else:
                    return render_template('password_required.html', 
                                         short_code=short_code, 
                                         error="Invalid password"), 401
            else:
                return render_template('password_required.html', short_code=short_code)
    
    # Process redirect
    redirect_url, link, click, error = redirect_engine.process_redirect(short_code)
    
    if error:
        if "expired" in error.lower():
            return render_template('error.html', 
                                 error="Link Expired", 
                                 message="This link has expired and is no longer available."), 410
        elif "click limit" in error.lower():
            return render_template('error.html', 
                                 error="Limit Reached", 
                                 message="This link has reached its click limit."), 410
        else:
            return render_template('error.html', 
                                 error="Link Unavailable", 
                                 message=error), 410
    
    return redirect(redirect_url)


@app.route('/link/<int:link_id>')
def view_link(link_id):
    """View link details and analytics"""
    link = shortener.get_link_by_id(link_id)
    
    if not link:
        flash('Link not found', 'error')
        return redirect(url_for('index'))
    
    # Get analytics
    stats = analytics.get_summary_stats(link)
    device_breakdown = analytics.get_device_breakdown(link)
    country_breakdown = analytics.get_country_breakdown(link)
    referrer_breakdown = analytics.get_referrer_breakdown(link)
    timeline = analytics.get_click_timeline(link, days=30)
    
    # Get redirect rules
    rules = RedirectRule.query.filter_by(link_id=link_id).order_by(RedirectRule.priority).all()
    
    # Get anomalies
    anomalies = analytics.detect_anomalies(link)
    
    return render_template('link_detail.html', 
                         link=link, 
                         stats=stats,
                         device_breakdown=device_breakdown,
                         country_breakdown=country_breakdown,
                         referrer_breakdown=referrer_breakdown,
                         timeline=timeline,
                         rules=rules,
                         anomalies=anomalies)


@app.route('/links')
def list_links():
    """List all links"""
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 20, type=int)
    
    pagination = shortener.get_all_links(page=page, per_page=per_page)
    
    # Get summary stats
    summary = analytics.get_all_links_summary()
    
    return render_template('links.html', 
                         pagination=pagination, 
                         summary=summary)


@app.route('/link/<int:link_id>/edit', methods=['GET', 'POST'])
def edit_link(link_id):
    """Edit link settings"""
    link = shortener.get_link_by_id(link_id)
    
    if not link:
        flash('Link not found', 'error')
        return redirect(url_for('index'))
    
    if request.method == 'POST':
        title = request.form.get('title', '').strip() or None
        description = request.form.get('description', '').strip() or None
        is_active = request.form.get('is_active') == 'on'
        
        # Update expiry
        expires_at = None
        expiry_date = request.form.get('expiry_date')
        if expiry_date:
            expires_at = datetime.strptime(expiry_date, "%Y-%m-%d")
        
        # Update click limit
        click_limit = None
        if request.form.get('click_limit'):
            try:
                click_limit = int(request.form.get('click_limit'))
            except ValueError:
                pass
        
        shortener.update_link(
            link, 
            title=title, 
            description=description,
            expires_at=expires_at,
            click_limit=click_limit,
            is_active=is_active
        )
        
        flash('Link updated successfully!', 'success')
        return redirect(url_for('view_link', link_id=link_id))
    
    return render_template('edit_link.html', link=link)


@app.route('/link/<int:link_id>/delete', methods=['POST'])
def delete_link(link_id):
    """Delete a link"""
    link = shortener.get_link_by_id(link_id)
    
    if link:
        shortener.delete_link(link)
        flash('Link deleted successfully', 'success')
    
    return redirect(url_for('list_links'))


@app.route('/link/<int:link_id>/rules', methods=['GET', 'POST'])
def manage_rules(link_id):
    """Manage redirect rules for a link"""
    link = shortener.get_link_by_id(link_id)
    
    if not link:
        flash('Link not found', 'error')
        return redirect(url_for('index'))
    
    if request.method == 'POST':
        action = request.form.get('action')
        
        if action == 'add':
            rule_type = request.form.get('rule_type')
            priority = int(request.form.get('priority', 10))
            
            # Parse condition based on rule type
            condition = {}
            if rule_type == 'device':
                condition = {
                    'mobile': request.form.get('mobile_url', ''),
                    'desktop': request.form.get('desktop_url', '')
                }
                # Remove empty values
                condition = {k: v for k, v in condition.items() if v}
            
            elif rule_type == 'geo':
                # Parse country:URL pairs
                geo_rules = request.form.get('geo_rules', '')
                for line in geo_rules.strip().split('\n'):
                    if ':' in line:
                        parts = line.split(':', 1)
                        country = parts[0].strip().upper()
                        url = parts[1].strip()
                        if country and url:
                            condition[country] = url
            
            elif rule_type == 'time':
                condition = {
                    'start': request.form.get('start_time', '00:00'),
                    'end': request.form.get('end_time', '23:59'),
                    'active_url': request.form.get('active_url', ''),
                    'inactive_url': request.form.get('inactive_url', '')
                }
                # Remove empty URLs
                condition = {k: v for k, v in condition.items() if v}
            
            elif rule_type == 'referrer':
                referrer_rules = request.form.get('referrer_rules', '')
                for line in referrer_rules.strip().split('\n'):
                    if ':' in line:
                        parts = line.split(':', 1)
                        domain = parts[0].strip()
                        url = parts[1].strip()
                        if domain and url:
                            condition[domain] = url
            
            if condition:
                # Check rule limit
                current_rules = RedirectRule.query.filter_by(link_id=link_id).count()
                if current_rules >= app.config.get('MAX_REDIRECT_RULES', 10):
                    flash(f'Maximum {app.config.get("MAX_REDIRECT_RULES", 10)} rules per link', 'error')
                else:
                    redirect_engine.add_redirect_rule(link, rule_type, condition, priority)
                    flash('Rule added successfully!', 'success')
        
        elif action == 'delete':
            rule_id = int(request.form.get('rule_id'))
            rule = RedirectRule.query.get(rule_id)
            if rule and rule.link_id == link_id:
                redirect_engine.delete_redirect_rule(rule)
                flash('Rule deleted', 'success')
        
        elif action == 'toggle':
            rule_id = int(request.form.get('rule_id'))
            rule = RedirectRule.query.get(rule_id)
            if rule and rule.link_id == link_id:
                redirect_engine.update_redirect_rule(rule, is_active=not rule.is_active)
                flash('Rule updated', 'success')
        
        return redirect(url_for('manage_rules', link_id=link_id))
    
    # GET request - show rules
    rules = RedirectRule.query.filter_by(link_id=link_id).order_by(RedirectRule.priority).all()
    
    return render_template('manage_rules.html', link=link, rules=rules)


@app.route('/analytics')
def analytics_dashboard():
    """Analytics dashboard for all links"""
    summary = analytics.get_all_links_summary()
    
    # Get recent activity
    recent_clicks = Click.query.order_by(Click.timestamp.desc()).limit(50).all()
    
    return render_template('analytics.html', summary=summary, recent_clicks=recent_clicks)


@app.route('/link/<int:link_id>/export')
def export_link_data(link_id):
    """Export link click data"""
    link = shortener.get_link_by_id(link_id)
    
    if not link:
        flash('Link not found', 'error')
        return redirect(url_for('index'))
    
    format_type = request.args.get('format', 'csv')
    data = analytics.export_click_data(link, format_type)
    
    if format_type == 'csv':
        return app.response_class(
            data,
            mimetype='text/csv',
            headers={'Content-Disposition': f'attachment;filename=link_{link.short_code}_clicks.csv'}
        )
    else:
        return app.response_class(
            data,
            mimetype='application/json',
            headers={'Content-Disposition': f'attachment;filename=link_{link.short_code}_clicks.json'}
        )


# ==================== API Routes ====================

@app.route('/api/shorten', methods=['POST'])
@require_api_key
def api_shorten():
    """API endpoint to create a short link"""
    data = request.get_json()
    
    if not data or 'url' not in data:
        return jsonify({'error': 'URL is required'}), 400
    
    url = data.get('url')
    custom_alias = data.get('alias')
    title = data.get('title')
    description = data.get('description')
    
    # Handle expiry
    expires_at = None
    if data.get('expires_in_hours'):
        try:
            hours = int(data.get('expires_in_hours'))
            expires_at = datetime.utcnow() + timedelta(hours=hours)
        except ValueError:
            pass
    
    click_limit = data.get('click_limit')
    if click_limit:
        try:
            click_limit = int(click_limit)
        except ValueError:
            click_limit = None
    
    link, error = shortener.create_link(
        url=url,
        custom_alias=custom_alias,
        title=title,
        description=description,
        expires_at=expires_at,
        click_limit=click_limit
    )
    
    if error:
        return jsonify({'error': error}), 400
    
    return jsonify({
        'success': True,
        'short_code': link.short_code,
        'short_url': shortener.get_short_url(link.short_code),
        'original_url': link.original_url,
        'link_id': link.id
    })


@app.route('/api/link/<short_code>', methods=['GET'])
@require_api_key
def api_get_link(short_code):
    """API endpoint to get link info"""
    link = shortener.get_link(short_code)
    
    if not link:
        return jsonify({'error': 'Link not found'}), 404
    
    return jsonify(link.to_dict())


@app.route('/api/link/<short_code>/stats', methods=['GET'])
@require_api_key
def api_get_stats(short_code):
    """API endpoint to get link statistics"""
    link = shortener.get_link(short_code)
    
    if not link:
        return jsonify({'error': 'Link not found'}), 404
    
    stats = analytics.get_summary_stats(link)
    device_breakdown = analytics.get_device_breakdown(link)
    country_breakdown = analytics.get_country_breakdown(link)
    
    return jsonify({
        'summary': stats,
        'devices': device_breakdown,
        'countries': country_breakdown
    })


@app.route('/api/link/<short_code>/rules', methods=['POST'])
@require_api_key
def api_add_rule(short_code):
    """API endpoint to add a redirect rule"""
    link = shortener.get_link(short_code)
    
    if not link:
        return jsonify({'error': 'Link not found'}), 404
    
    data = request.get_json()
    rule_type = data.get('rule_type')
    condition = data.get('condition')
    priority = data.get('priority', 10)
    
    if not rule_type or not condition:
        return jsonify({'error': 'rule_type and condition are required'}), 400
    
    rule, error = redirect_engine.add_redirect_rule(link, rule_type, condition, priority)
    
    if error:
        return jsonify({'error': error}), 400
    
    return jsonify({'success': True, 'rule': rule.to_dict()})


@app.route('/api/stats')
@require_api_key
def api_overall_stats():
    """API endpoint for overall statistics"""
    summary = analytics.get_all_links_summary()
    return jsonify(summary)


# ==================== Error Handlers ====================

@app.errorhandler(404)
def not_found(e):
    return render_template('error.html', 
                         error="Page Not Found", 
                         message="The requested page could not be found."), 404


@app.errorhandler(500)
def server_error(e):
    return render_template('error.html', 
                         error="Server Error", 
                         message="An unexpected error occurred. Please try again later."), 500


# ==================== Database Initialization ====================

def init_db():
    """Initialize the database"""
    with app.app_context():
        db.create_all()
        print("Database initialized successfully!")


# ==================== Main Entry Point ====================

if __name__ == '__main__':
    init_db()
    app.run(debug=True, host='0.0.0.0', port=5000)