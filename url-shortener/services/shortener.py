import re
import string
import random
import hashlib
from urllib.parse import urlparse

import shortuuid
from flask import current_app

from models.link import db, Link


class URLShortener:
    """Service for URL shortening operations"""
    
    # Characters allowed in short codes (base62)
    ALPHABET = string.ascii_letters + string.digits
    
    # Default short code length
    DEFAULT_LENGTH = 6
    
    def __init__(self, app=None):
        self.app = app
        if app is not None:
            self.init_app(app)
    
    def init_app(self, app):
        """Initialize with Flask app"""
        self.app = app
    
    @property
    def base_url(self):
        """Get the base URL for short links"""
        if self.app:
            return self.app.config.get('BASE_URL', 'http://localhost:5000')
        return 'http://localhost:5000'
    
    def is_valid_url(self, url):
        """
        Validate if a URL is properly formatted
        
        Args:
            url: The URL to validate
            
        Returns:
            bool: True if valid, False otherwise
        """
        if not url:
            return False
        
        # Check minimum length
        if len(url) < 10:
            return False
        
        # Parse URL
        try:
            result = urlparse(url)
            return all([result.scheme, result.netloc])
        except Exception:
            return False
    
    def normalize_url(self, url):
        """
        Normalize URL by adding https:// if no scheme present
        
        Args:
            url: The URL to normalize
            
        Returns:
            str: Normalized URL
        """
        if not url.startswith(('http://', 'https://')):
            url = 'https://' + url
        return url.lower().rstrip('/')
    
    def generate_short_code(self, length=None):
        """
        Generate a unique short code
        
        Args:
            length: Length of the short code (default: DEFAULT_LENGTH)
            
        Returns:
            str: Generated short code
        """
        if length is None:
            length = self.app.config.get('SHORT_CODE_LENGTH', self.DEFAULT_LENGTH) if self.app else self.DEFAULT_LENGTH
        
        # Use shortuuid for better randomness
        return shortuuid.uuid()[:length]
    
    def generate_hash_based_code(self, url, length=None):
        """
        Generate a deterministic short code based on URL hash
        
        This ensures the same URL gets the same short code
        
        Args:
            url: The URL to generate code for
            length: Length of the short code
            
        Returns:
            str: Generated short code
        """
        if length is None:
            length = self.app.config.get('SHORT_CODE_LENGTH', self.DEFAULT_LENGTH) if self.app else self.DEFAULT_LENGTH
        
        # Create hash
        hash_obj = hashlib.md5(url.encode())
        hash_bytes = hash_obj.digest()
        
        # Convert to base62
        code = ''
        for byte in hash_bytes[:length]:
            code += self.ALPHABET[byte % len(self.ALPHABET)]
        
        return code
    
    def is_code_unique(self, code, exclude_link_id=None):
        """
        Check if a short code is unique
        
        Args:
            code: The short code to check
            exclude_link_id: Optional link ID to exclude from check
            
        Returns:
            bool: True if unique, False otherwise
        """
        query = Link.query.filter_by(short_code=code)
        if exclude_link_id:
            query = query.filter(Link.id != exclude_link_id)
        return query.first() is None
    
    def is_alias_unique(self, alias, exclude_link_id=None):
        """
        Check if a custom alias is unique
        
        Args:
            alias: The alias to check
            exclude_link_id: Optional link ID to exclude
            
        Returns:
            bool: True if unique, False otherwise
        """
        query = Link.query.filter_by(custom_alias=alias)
        if exclude_link_id:
            query = query.filter(Link.id != exclude_link_id)
        return query.first() is None
    
    def is_valid_alias(self, alias):
        """
        Check if an alias is valid (alphanumeric and hyphens only)
        
        Args:
            alias: The alias to validate
            
        Returns:
            bool: True if valid, False otherwise
        """
        if not alias or len(alias) < 3 or len(alias) > 50:
            return False
        
        return bool(re.match(r'^[a-zA-Z0-9-]+$', alias))
    
    def find_existing_link(self, url):
        """
        Find an existing link for the given URL
        
        Args:
            url: The normalized URL to search for
            
        Returns:
            Link: Existing link or None
        """
        return Link.query.filter_by(original_url=url).first()
    
    def create_link(self, url, custom_alias=None, title=None, description=None,
                   expires_at=None, click_limit=None, password=None, owner_id=None):
        """
        Create a new shortened link
        
        Args:
            url: The long URL to shorten
            custom_alias: Optional custom alias
            title: Optional title for the link
            description: Optional description
            expires_at: Optional expiration datetime
            click_limit: Optional click limit
            password: Optional password for protection
            owner_id: Optional owner ID
            
        Returns:
            tuple: (Link object, error message or None)
        """
        # Validate URL
        if not self.is_valid_url(url):
            return None, "Invalid URL format. Please provide a valid URL."
        
        # Normalize URL
        url = self.normalize_url(url)
        
        # Check for existing link (optional - can be disabled for multiple links to same URL)
        # existing = self.find_existing_link(url)
        # if existing:
        #     return existing, None
        
        # Handle custom alias
        short_code = None
        if custom_alias:
            if not self.is_valid_alias(custom_alias):
                return None, "Invalid alias. Use 3-50 alphanumeric characters or hyphens."
            if not self.is_alias_unique(custom_alias):
                return None, "This alias is already taken."
            short_code = custom_alias
        else:
            # Generate unique short code
            max_attempts = 100
            for _ in range(max_attempts):
                short_code = self.generate_short_code()
                if self.is_code_unique(short_code):
                    break
            else:
                return None, "Failed to generate unique short code. Please try again."
        
        # Create link
        link = Link(
            short_code=short_code,
            original_url=url,
            custom_alias=custom_alias,
            title=title,
            description=description,
            expires_at=expires_at,
            click_limit=click_limit,
            password=password,
            owner_id=owner_id
        )
        
        try:
            db.session.add(link)
            db.session.commit()
            return link, None
        except Exception as e:
            db.session.rollback()
            return None, f"Database error: {str(e)}"
    
    def get_link(self, short_code):
        """
        Get a link by its short code
        
        Args:
            short_code: The short code or custom alias
            
        Returns:
            Link: The link object or None
        """
        return Link.query.filter(
            (Link.short_code == short_code) | (Link.custom_alias == short_code)
        ).first()
    
    def get_link_by_id(self, link_id):
        """
        Get a link by its ID
        
        Args:
            link_id: The link ID
            
        Returns:
            Link: The link object or None
        """
        return Link.query.get(link_id)
    
    def get_full_url(self, short_code):
        """
        Get the full URL for a short code
        
        Args:
            short_code: The short code
            
        Returns:
            str: Full URL or None
        """
        link = self.get_link(short_code)
        if link and link.is_available:
            return link.original_url
        return None
    
    def get_short_url(self, short_code):
        """
        Get the full short URL (including domain)
        
        Args:
            short_code: The short code
            
        Returns:
            str: Full short URL
        """
        return f"{self.base_url}/{short_code}"
    
    def update_link(self, link, **kwargs):
        """
        Update a link with new values
        
        Args:
            link: The link to update
            **kwargs: Fields to update
            
        Returns:
            tuple: (Updated link, error message or None)
        """
        allowed_fields = ['title', 'description', 'expires_at', 'click_limit', 'is_active']
        
        for key, value in kwargs.items():
            if key in allowed_fields and hasattr(link, key):
                setattr(link, key, value)
        
        try:
            db.session.commit()
            return link, None
        except Exception as e:
            db.session.rollback()
            return None, f"Database error: {str(e)}"
    
    def delete_link(self, link):
        """
        Delete a link
        
        Args:
            link: The link to delete
            
        Returns:
            tuple: (success bool, error message or None)
        """
        try:
            db.session.delete(link)
            db.session.commit()
            return True, None
        except Exception as e:
            db.session.rollback()
            return False, f"Database error: {str(e)}"
    
    def get_all_links(self, page=1, per_page=20, owner_id=None):
        """
        Get all links with pagination
        
        Args:
            page: Page number
            per_page: Items per page
            owner_id: Optional owner ID filter
            
        Returns:
            Pagination object
        """
        query = Link.query.order_by(Link.created_at.desc())
        
        if owner_id:
            query = query.filter_by(owner_id=owner_id)
        
        return query.paginate(page=page, per_page=per_page, error_out=False)
    
    def get_stats_summary(self, link):
        """
        Get summary statistics for a link
        
        Args:
            link: The link object
            
        Returns:
            dict: Statistics summary
        """
        total_clicks = link.clicks.count()
        
        # Get unique visitors (by IP)
        unique_visitors = link.clicks.distinct('ip_address').count()
        
        return {
            'total_clicks': total_clicks,
            'unique_visitors': unique_visitors,
            'click_through_rate': round((unique_visitors / total_clicks * 100) if total_clicks > 0 else 0, 2)
        }