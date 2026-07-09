from datetime import datetime
from flask_sqlalchemy import SQLAlchemy
import json

db = SQLAlchemy()


class Link(db.Model):
    """Main Link model for storing shortened URLs"""
    __tablename__ = 'links'

    id = db.Column(db.Integer, primary_key=True)
    short_code = db.Column(db.String(20), unique=True, nullable=False, index=True)
    original_url = db.Column(db.String(2048), nullable=False)
    custom_alias = db.Column(db.String(50), unique=True, nullable=True)
    
    # Link settings
    title = db.Column(db.String(200), nullable=True)
    description = db.Column(db.Text, nullable=True)
    
    # Expiry settings
    expires_at = db.Column(db.DateTime, nullable=True)
    click_limit = db.Column(db.Integer, nullable=True)
    click_count = db.Column(db.Integer, default=0)
    
    # Security
    password = db.Column(db.String(256), nullable=True)
    is_active = db.Column(db.Boolean, default=True)
    
    # Owner (for future auth support)
    owner_id = db.Column(db.Integer, nullable=True)
    
    # Timestamps
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    clicks = db.relationship('Click', backref='link', lazy='dynamic', cascade='all, delete-orphan')
    redirect_rules = db.relationship('RedirectRule', backref='link', lazy='dynamic', cascade='all, delete-orphan')
    
    def __repr__(self):
        return f'<Link {self.short_code}>'
    
    @property
    def is_expired(self):
        """Check if the link has expired based on time"""
        if self.expires_at and datetime.utcnow() > self.expires_at:
            return True
        return False
    
    @property
    def is_click_limit_reached(self):
        """Check if the link has reached its click limit"""
        if self.click_limit and self.click_count >= self.click_limit:
            return True
        return False
    
    @property
    def is_available(self):
        """Check if the link is available for redirect"""
        return self.is_active and not self.is_expired and not self.is_click_limit_reached
    
    def increment_click_count(self):
        """Increment the click count"""
        self.click_count += 1
        db.session.commit()
    
    def to_dict(self):
        """Convert link to dictionary"""
        return {
            'id': self.id,
            'short_code': self.short_code,
            'custom_alias': self.custom_alias,
            'original_url': self.original_url,
            'title': self.title,
            'description': self.description,
            'expires_at': self.expires_at.isoformat() if self.expires_at else None,
            'click_limit': self.click_limit,
            'click_count': self.click_count,
            'has_password': self.password is not None,
            'is_active': self.is_active,
            'created_at': self.created_at.isoformat(),
            'is_expired': self.is_expired,
            'is_click_limit_reached': self.is_click_limit_reached
        }


class Click(db.Model):
    """Model for tracking click analytics"""
    __tablename__ = 'clicks'

    id = db.Column(db.Integer, primary_key=True)
    link_id = db.Column(db.Integer, db.ForeignKey('links.id'), nullable=False, index=True)
    
    # Timestamp
    timestamp = db.Column(db.DateTime, default=datetime.utcnow, index=True)
    
    # Visitor info
    ip_address = db.Column(db.String(45), nullable=True)  # IPv6 compatible
    country = db.Column(db.String(2), nullable=True)  # ISO country code
    city = db.Column(db.String(100), nullable=True)
    
    # Device info
    device_type = db.Column(db.String(20), nullable=True)  # mobile, tablet, desktop
    browser = db.Column(db.String(50), nullable=True)
    browser_version = db.Column(db.String(20), nullable=True)
    os = db.Column(db.String(50), nullable=True)
    os_version = db.Column(db.String(20), nullable=True)
    
    # Referrer info
    referrer = db.Column(db.String(1024), nullable=True)
    referrer_domain = db.Column(db.String(256), nullable=True)
    
    # User agent (raw)
    user_agent = db.Column(db.String(1024), nullable=True)
    
    # Redirected to (in case of conditional redirect)
    redirected_url = db.Column(db.String(2048), nullable=True)
    
    def __repr__(self):
        return f'<Click {self.id} for Link {self.link_id}>'
    
    def to_dict(self):
        """Convert click to dictionary"""
        return {
            'id': self.id,
            'link_id': self.link_id,
            'timestamp': self.timestamp.isoformat(),
            'ip_address': self.ip_address,
            'country': self.country,
            'city': self.city,
            'device_type': self.device_type,
            'browser': self.browser,
            'os': self.os,
            'referrer': self.referrer,
            'redirected_url': self.redirected_url
        }


class RedirectRule(db.Model):
    """Model for conditional redirect rules"""
    __tablename__ = 'redirect_rules'

    id = db.Column(db.Integer, primary_key=True)
    link_id = db.Column(db.Integer, db.ForeignKey('links.id'), nullable=False, index=True)
    
    # Rule type: 'device', 'geo', 'time', 'referrer'
    rule_type = db.Column(db.String(20), nullable=False)
    
    # Condition details (stored as JSON)
    # For device: {"mobile": "https://...", "desktop": "https://..."}
    # For geo: {"IN": "https://...", "US": "https://..."}
    # For time: {"start": "09:00", "end": "17:00", "timezone": "Asia/Kolkata", "active_url": "...", "inactive_url": "..."}
    # For referrer: {"domain.com": "https://...", "default": "https://..."}
    condition = db.Column(db.Text, nullable=False)  # JSON string
    
    # Priority (lower number = higher priority)
    priority = db.Column(db.Integer, default=10)
    
    # Whether this rule is active
    is_active = db.Column(db.Boolean, default=True)
    
    def __repr__(self):
        return f'<RedirectRule {self.rule_type} for Link {self.link_id}>'
    
    @property
    def condition_dict(self):
        """Get condition as a dictionary"""
        return json.loads(self.condition)
    
    @condition_dict.setter
    def condition_dict(self, value):
        """Set condition from a dictionary"""
        self.condition = json.dumps(value)
    
    def to_dict(self):
        """Convert rule to dictionary"""
        return {
            'id': self.id,
            'link_id': self.link_id,
            'rule_type': self.rule_type,
            'condition': self.condition_dict,
            'priority': self.priority,
            'is_active': self.is_active
        }