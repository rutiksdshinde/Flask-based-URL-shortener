from datetime import datetime, time
from user_agents import parse
from flask import request

from models.link import db, Link, Click, RedirectRule


class RedirectEngine:
    """
    Intelligent redirect engine with conditional routing capabilities.
    
    This engine evaluates redirect rules in priority order and determines
    the final destination URL based on various conditions like device type,
    geographic location, time of day, and referrer.
    """
    
    # Default expired/expired page URLs
    DEFAULT_EXPIRED_URL = '/expired'
    DEFAULT_PASSWORD_URL = '/password-required'
    
    def __init__(self, app=None):
        self.app = app
        if app is not None:
            self.init_app(app)
    
    def init_app(self, app):
        """Initialize with Flask app"""
        self.app = app
    
    def detect_device_info(self, user_agent_string):
        """
        Parse user agent to detect device information
        
        Args:
            user_agent_string: Raw user agent string
            
        Returns:
            dict: Device information
        """
        ua = parse(user_agent_string) if user_agent_string else parse("")
        
        # Determine device type
        if ua.is_mobile:
            device_type = 'mobile'
        elif ua.is_tablet:
            device_type = 'tablet'
        else:
            device_type = 'desktop'
        
        return {
            'device_type': device_type,
            'browser': ua.browser.family if ua.browser.family else 'Unknown',
            'browser_version': ua.browser.version_string if ua.browser.version else '',
            'os': ua.os.family if ua.os.family else 'Unknown',
            'os_version': ua.os.version_string if ua.os.version else '',
            'is_mobile': ua.is_mobile,
            'is_tablet': ua.is_tablet,
            'is_bot': ua.is_bot
        }
    
    def get_referrer_domain(self, referrer_url):
        """
        Extract domain from referrer URL
        
        Args:
            referrer_url: Full referrer URL
            
        Returns:
            str: Domain name or empty string
        """
        if not referrer_url:
            return ''
        
        try:
            from urllib.parse import urlparse
            parsed = urlparse(referrer_url)
            return parsed.netloc.lower()
        except Exception:
            return ''
    
    def get_visitor_location(self, ip_address):
        """
        Get visitor's approximate location from IP address
        
        Uses GeoIP2 library with MaxMind database.
        Falls back to IP-API.com free API if database not available.
        
        Args:
            ip_address: Visitor's IP address
            
        Returns:
            dict: Location info with country code and city
        """
        result = {'country': 'XX', 'city': 'Unknown'}
        
        if not ip_address:
            return result
        
        # Try using GeoIP2 with local database
        try:
            import geoip2.database
            import os
            
            # Look for GeoIP2 database
            db_paths = [
                os.path.join(os.path.dirname(__file__), '..', 'GeoLite2-City.mmdb'),
                '/usr/share/GeoIP/GeoLite2-City.mmdb',
                '/var/lib/geoip2/GeoLite2-City.mmdb',
            ]
            
            for db_path in db_paths:
                if os.path.exists(db_path):
                    reader = geoip2.database.Reader(db_path)
                    try:
                        response = reader.city(ip_address)
                        result['country'] = response.country.iso_code or 'XX'
                        result['city'] = response.city.name or 'Unknown'
                    except Exception:
                        pass
                    finally:
                        reader.close()
                    break
            
        except ImportError:
            pass
        
        # Fallback to IP-API.com (free, no API key required for low volume)
        if result['country'] == 'XX':
            try:
                import urllib.request
                import json
                
                url = f"http://ip-api.com/json/{ip_address}?fields=countryCode,city"
                req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
                with urllib.request.urlopen(req, timeout=2) as response:
                    data = json.loads(response.read().decode())
                    if data.get('status') == 'success':
                        result['country'] = data.get('countryCode', 'XX')
                        result['city'] = data.get('city', 'Unknown')
            except Exception:
                pass
        
        return result
    
    def evaluate_device_rule(self, rule, device_info):
        """
        Evaluate a device-based redirect rule
        
        Args:
            rule: RedirectRule object
            device_info: Dict with device information
            
        Returns:
            tuple: (matched: bool, redirect_url: str or None)
        """
        condition = rule.condition_dict
        device_type = device_info.get('device_type', 'desktop')
        
        # Check for exact device type match
        if device_type in condition:
            return True, condition[device_type]
        
        # Check for 'mobile' matching both mobile and tablet
        if device_type == 'tablet' and 'mobile' in condition:
            return True, condition['mobile']
        
        return False, None
    
    def evaluate_geo_rule(self, rule, location_info):
        """
        Evaluate a geographic redirect rule
        
        Args:
            rule: RedirectRule object
            location_info: Dict with location information
            
        Returns:
            tuple: (matched: bool, redirect_url: str or None)
        """
        condition = rule.condition_dict
        country = location_info.get('country', 'XX')
        
        # Check for exact country match
        if country in condition:
            return True, condition[country]
        
        # Check for region groups
        region_groups = {
            'EU': ['AT', 'BE', 'BG', 'HR', 'CY', 'CZ', 'DK', 'EE', 'FI', 'FR', 
                   'DE', 'GR', 'HU', 'IE', 'IT', 'LV', 'LT', 'LU', 'MT', 'NL', 
                   'PL', 'PT', 'RO', 'SK', 'SI', 'ES', 'SE'],
            'NA': ['US', 'CA', 'MX'],
            'ASIA': ['CN', 'JP', 'KR', 'IN', 'ID', 'TH', 'VN', 'PH', 'MY', 'SG'],
        }
        
        for group, countries in region_groups.items():
            if group in condition and country in countries:
                return True, condition[group]
        
        return False, None
    
    def evaluate_time_rule(self, rule):
        """
        Evaluate a time-based redirect rule
        
        Args:
            rule: RedirectRule object
            
        Returns:
            tuple: (matched: bool, redirect_url: str or None)
        """
        condition = rule.condition_dict
        
        try:
            start_str = condition.get('start', '00:00')
            end_str = condition.get('end', '23:59')
            active_url = condition.get('active_url')
            inactive_url = condition.get('inactive_url')
            
            # Parse times
            start_time = datetime.strptime(start_str, '%H:%M').time()
            end_time = datetime.strptime(end_str, '%H:%M').time()
            
            # Get current time
            now = datetime.now()
            current_time = now.time()
            
            # Check if within time range
            is_active = False
            if start_time <= end_time:
                # Normal range (e.g., 09:00 - 17:00)
                is_active = start_time <= current_time <= end_time
            else:
                # Overnight range (e.g., 22:00 - 06:00)
                is_active = current_time >= start_time or current_time <= end_time
            
            # Check day of week if specified
            if is_active and 'days' in condition:
                days = condition['days']  # List of day numbers (0=Monday, 6=Sunday)
                if now.weekday() not in days:
                    is_active = False
            
            if is_active and active_url:
                return True, active_url
            elif not is_active and inactive_url:
                return True, inactive_url
            
            return False, None
            
        except (ValueError, TypeError):
            return False, None
    
    def evaluate_referrer_rule(self, rule, referrer_domain):
        """
        Evaluate a referrer-based redirect rule
        
        Args:
            rule: RedirectRule object
            referrer_domain: Domain of the referrer
            
        Returns:
            tuple: (matched: bool, redirect_url: str or None)
        """
        condition = rule.condition_dict
        
        # Check for exact domain match
        if referrer_domain in condition:
            return True, condition[referrer_domain]
        
        # Check for partial match (subdomain)
        for domain in condition:
            if domain.startswith('*.') and referrer_domain.endswith(domain[1:]):
                return True, condition[domain]
        
        # Check for default
        if 'default' in condition:
            return True, condition['default']
        
        return False, None
    
    def evaluate_all_rules(self, link, device_info, location_info, referrer_domain):
        """
        Evaluate all redirect rules for a link in priority order
        
        Args:
            link: Link object
            device_info: Dict with device information
            location_info: Dict with location information
            referrer_domain: Domain of the referrer
            
        Returns:
            str: Final redirect URL
        """
        # Get all active rules ordered by priority
        rules = RedirectRule.query.filter_by(
            link_id=link.id,
            is_active=True
        ).order_by(RedirectRule.priority).all()
        
        for rule in rules:
            matched = False
            redirect_url = None
            
            if rule.rule_type == 'device':
                matched, redirect_url = self.evaluate_device_rule(rule, device_info)
            elif rule.rule_type == 'geo':
                matched, redirect_url = self.evaluate_geo_rule(rule, location_info)
            elif rule.rule_type == 'time':
                matched, redirect_url = self.evaluate_time_rule(rule)
            elif rule.rule_type == 'referrer':
                matched, redirect_url = self.evaluate_referrer_rule(rule, referrer_domain)
            
            if matched and redirect_url:
                return redirect_url
        
        # No rules matched, return original URL
        return link.original_url
    
    def process_redirect(self, short_code):
        """
        Main method to process a redirect request
        
        Args:
            short_code: The short code to redirect
            
        Returns:
            tuple: (redirect_url, link, click_record, error)
        """
        # Get the link
        link = Link.query.filter(
            (Link.short_code == short_code) | (Link.custom_alias == short_code)
        ).first()
        
        if not link:
            return None, None, None, "Link not found"
        
        # Check if link is active
        if not link.is_active:
            return None, link, None, "Link is deactivated"
        
        # Check if link is expired
        if link.is_expired:
            return None, link, None, "Link has expired"
        
        # Check if click limit reached
        if link.is_click_limit_reached:
            return None, link, None, "Click limit reached"
        
        # Get request info
        user_agent = request.headers.get('User-Agent', '')
        referrer = request.headers.get('Referer', '')
        ip_address = request.remote_addr
        
        # Detect device info
        device_info = self.detect_device_info(user_agent)
        
        # Get location info
        location_info = self.get_visitor_location(ip_address)
        
        # Get referrer domain
        referrer_domain = self.get_referrer_domain(referrer)
        
        # Evaluate redirect rules
        redirect_url = self.evaluate_all_rules(
            link, device_info, location_info, referrer_domain
        )
        
        # Create click record
        click = Click(
            link_id=link.id,
            ip_address=ip_address,
            country=location_info['country'],
            city=location_info['city'],
            device_type=device_info['device_type'],
            browser=device_info['browser'],
            browser_version=device_info['browser_version'],
            os=device_info['os'],
            os_version=device_info['os_version'],
            referrer=referrer,
            referrer_domain=referrer_domain,
            user_agent=user_agent,
            redirected_url=redirect_url
        )
        
        # Update click count
        link.click_count += 1
        
        try:
            db.session.add(click)
            db.session.commit()
        except Exception as e:
            db.session.rollback()
            # Log error but don't fail the redirect
            if self.app:
                self.app.logger.error(f"Failed to record click: {e}")
        
        return redirect_url, link, click, None
    
    def add_redirect_rule(self, link, rule_type, condition, priority=10):
        """
        Add a redirect rule to a link
        
        Args:
            link: Link object
            rule_type: Type of rule ('device', 'geo', 'time', 'referrer')
            condition: Dict with condition details
            priority: Rule priority (lower = higher priority)
            
        Returns:
            tuple: (RedirectRule, error message or None)
        """
        # Validate rule type
        valid_types = ['device', 'geo', 'time', 'referrer']
        if rule_type not in valid_types:
            return None, f"Invalid rule type. Must be one of: {valid_types}"
        
        # Create rule
        rule = RedirectRule(
            link_id=link.id,
            rule_type=rule_type,
            priority=priority
        )
        rule.condition_dict = condition
        
        try:
            db.session.add(rule)
            db.session.commit()
            return rule, None
        except Exception as e:
            db.session.rollback()
            return None, f"Database error: {str(e)}"
    
    def update_redirect_rule(self, rule, condition=None, priority=None, is_active=None):
        """
        Update a redirect rule
        
        Args:
            rule: RedirectRule object
            condition: New condition dict (optional)
            priority: New priority (optional)
            is_active: New active status (optional)
            
        Returns:
            tuple: (RedirectRule, error message or None)
        """
        if condition is not None:
            rule.condition_dict = condition
        if priority is not None:
            rule.priority = priority
        if is_active is not None:
            rule.is_active = is_active
        
        try:
            db.session.commit()
            return rule, None
        except Exception as e:
            db.session.rollback()
            return None, f"Database error: {str(e)}"
    
    def delete_redirect_rule(self, rule):
        """
        Delete a redirect rule
        
        Args:
            rule: RedirectRule object
            
        Returns:
            tuple: (success bool, error message or None)
        """
        try:
            db.session.delete(rule)
            db.session.commit()
            return True, None
        except Exception as e:
            db.session.rollback()
            return False, f"Database error: {str(e)}"