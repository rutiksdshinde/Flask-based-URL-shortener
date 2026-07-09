from datetime import datetime, timedelta
from collections import defaultdict

from models.link import db, Link, Click


class AnalyticsService:
    """
    Service for analyzing click data and generating reports.
    
    Provides comprehensive analytics including:
    - Click trends over time
    - Device and browser breakdown
    - Geographic distribution
    - Referrer analysis
    - Anomaly detection
    """
    
    def __init__(self, app=None):
        self.app = app
        if app is not None:
            self.init_app(app)
    
    def init_app(self, app):
        """Initialize with Flask app"""
        self.app = app
    
    def get_click_timeline(self, link, days=30, interval='day'):
        """
        Get click counts over time
        
        Args:
            link: Link object or link_id
            days: Number of days to look back
            interval: 'day', 'hour', or 'minute'
            
        Returns:
            list: List of dicts with timestamp and count
        """
        link_id = link.id if hasattr(link, 'id') else link
        cutoff_date = datetime.utcnow() - timedelta(days=days)
        
        clicks = Click.query.filter(
            Click.link_id == link_id,
            Click.timestamp >= cutoff_date
        ).order_by(Click.timestamp).all()
        
        # Group by interval
        groups = defaultdict(int)
        for click in clicks:
            if interval == 'hour':
                key = click.timestamp.strftime('%Y-%m-%d %H:00')
            elif interval == 'minute':
                key = click.timestamp.strftime('%Y-%m-%d %H:%M')
            else:  # day
                key = click.timestamp.strftime('%Y-%m-%d')
            groups[key] += 1
        
        # Convert to list and fill gaps
        result = []
        if interval == 'hour':
            for i in range(days * 24, 0, -1):
                dt = datetime.utcnow() - timedelta(hours=i)
                key = dt.strftime('%Y-%m-%d %H:00')
                result.append({'timestamp': key, 'count': groups.get(key, 0)})
        elif interval == 'minute':
            for i in range(60, 0, -1):
                dt = datetime.utcnow() - timedelta(minutes=i)
                key = dt.strftime('%Y-%m-%d %H:%M')
                result.append({'timestamp': key, 'count': groups.get(key, 0)})
        else:
            for i in range(days, 0, -1):
                dt = datetime.utcnow() - timedelta(days=i)
                key = dt.strftime('%Y-%m-%d')
                result.append({'timestamp': key, 'count': groups.get(key, 0)})
        
        return result
    
    def get_device_breakdown(self, link):
        """
        Get click breakdown by device type
        
        Args:
            link: Link object or link_id
            
        Returns:
            dict: Device type counts
        """
        link_id = link.id if hasattr(link, 'id') else link
        
        clicks = Click.query.filter_by(link_id=link_id).all()
        
        breakdown = defaultdict(int)
        for click in clicks:
            device_type = click.device_type or 'unknown'
            breakdown[device_type] += 1
        
        return dict(breakdown)
    
    def get_browser_breakdown(self, link):
        """
        Get click breakdown by browser
        
        Args:
            link: Link object or link_id
            
        Returns:
            dict: Browser counts
        """
        link_id = link.id if hasattr(link, 'id') else link
        
        clicks = Click.query.filter_by(link_id=link_id).all()
        
        breakdown = defaultdict(int)
        for click in clicks:
            browser = click.browser or 'Unknown'
            breakdown[browser] += 1
        
        return dict(breakdown)
    
    def get_os_breakdown(self, link):
        """
        Get click breakdown by operating system
        
        Args:
            link: Link object or link_id
            
        Returns:
            dict: OS counts
        """
        link_id = link.id if hasattr(link, 'id') else link
        
        clicks = Click.query.filter_by(link_id=link_id).all()
        
        breakdown = defaultdict(int)
        for click in clicks:
            os_name = click.os or 'Unknown'
            breakdown[os_name] += 1
        
        return dict(breakdown)
    
    def get_country_breakdown(self, link):
        """
        Get click breakdown by country
        
        Args:
            link: Link object or link_id
            
        Returns:
            dict: Country code counts
        """
        link_id = link.id if hasattr(link, 'id') else link
        
        clicks = Click.query.filter_by(link_id=link_id).all()
        
        breakdown = defaultdict(int)
        for click in clicks:
            country = click.country or 'XX'
            breakdown[country] += 1
        
        return dict(breakdown)
    
    def get_referrer_breakdown(self, link, top_n=10):
        """
        Get click breakdown by referrer
        
        Args:
            link: Link object or link_id
            top_n: Number of top referrers to return
            
        Returns:
            dict: Referrer domain counts
        """
        link_id = link.id if hasattr(link, 'id') else link
        
        clicks = Click.query.filter_by(link_id=link_id).all()
        
        breakdown = defaultdict(int)
        for click in clicks:
            referrer = click.referrer_domain or 'direct'
            breakdown[referrer] += 1
        
        # Sort and return top N
        sorted_referrers = sorted(breakdown.items(), key=lambda x: x[1], reverse=True)
        return dict(sorted_referrers[:top_n])
    
    def get_hourly_distribution(self, link):
        """
        Get click distribution by hour of day
        
        Args:
            link: Link object or link_id
            
        Returns:
            dict: Hour (0-23) counts
        """
        link_id = link.id if hasattr(link, 'id') else link
        
        clicks = Click.query.filter_by(link_id=link_id).all()
        
        distribution = defaultdict(int)
        for click in clicks:
            hour = click.timestamp.hour
            distribution[hour] += 1
        
        return dict(distribution)
    
    def get_daily_distribution(self, link):
        """
        Get click distribution by day of week
        
        Args:
            link: Link object or link_id
            
        Returns:
            dict: Day (0=Monday, 6=Sunday) counts
        """
        link_id = link.id if hasattr(link, 'id') else link
        
        clicks = Click.query.filter_by(link_id=link_id).all()
        
        distribution = defaultdict(int)
        for click in clicks:
            day = click.timestamp.weekday()
            distribution[day] += 1
        
        return dict(distribution)
    
    def get_summary_stats(self, link):
        """
        Get comprehensive summary statistics for a link
        
        Args:
            link: Link object or link_id
            
        Returns:
            dict: Summary statistics
        """
        link_id = link.id if hasattr(link, 'id') else link
        
        total_clicks = Click.query.filter_by(link_id=link_id).count()
        
        # Unique visitors (by IP)
        unique_visitors = db.session.query(Click.ip_address).filter_by(
            link_id=link_id
        ).distinct().count()
        
        # Get date range
        first_click = Click.query.filter_by(link_id=link_id).order_by(
            Click.timestamp.asc()
        ).first()
        last_click = Click.query.filter_by(link_id=link_id).order_by(
            Click.timestamp.desc()
        ).first()
        
        # Calculate average clicks per day
        if first_click and last_click:
            days_active = max(
                (last_click.timestamp - first_click.timestamp).days, 1
            )
            avg_clicks_per_day = round(total_clicks / days_active, 2)
        else:
            avg_clicks_per_day = 0
        
        # Get device breakdown for quick summary
        device_breakdown = self.get_device_breakdown(link_id)
        
        # Get country breakdown for top country
        country_breakdown = self.get_country_breakdown(link_id)
        top_country = max(country_breakdown, key=country_breakdown.get) if country_breakdown else 'N/A'
        
        return {
            'total_clicks': total_clicks,
            'unique_visitors': unique_visitors,
            'avg_clicks_per_day': avg_clicks_per_day,
            'first_click': first_click.timestamp.isoformat() if first_click else None,
            'last_click': last_click.timestamp.isoformat() if last_click else None,
            'top_device': max(device_breakdown, key=device_breakdown.get) if device_breakdown else 'N/A',
            'top_country': top_country,
            'mobile_percentage': round(
                (device_breakdown.get('mobile', 0) + device_breakdown.get('tablet', 0)) / 
                max(total_clicks, 1) * 100, 1
            )
        }
    
    def detect_anomalies(self, link, threshold=3.0):
        """
        Detect anomalous click patterns
        
        Uses statistical analysis to identify unusual spikes or drops in traffic.
        
        Args:
            link: Link object or link_id
            threshold: Number of standard deviations for anomaly detection
            
        Returns:
            list: List of anomaly descriptions
        """
        link_id = link.id if hasattr(link, 'id') else link
        anomalies = []
        
        # Get daily clicks for the last 30 days
        timeline = self.get_click_timeline(link_id, days=30, interval='day')
        
        if len(timeline) < 7:
            return anomalies  # Not enough data
        
        # Calculate statistics
        counts = [point['count'] for point in timeline]
        mean = sum(counts) / len(counts)
        variance = sum((x - mean) ** 2 for x in counts) / len(counts)
        std_dev = variance ** 0.5
        
        if std_dev == 0:
            return anomalies  # No variation
        
        # Check for anomalies in recent data
        for point in timeline[-7:]:
            if abs(point['count'] - mean) > threshold * std_dev:
                direction = "spike" if point['count'] > mean else "drop"
                anomalies.append({
                    'date': point['timestamp'],
                    'type': direction,
                    'count': point['count'],
                    'expected': round(mean, 1),
                    'deviation': round(abs(point['count'] - mean) / std_dev, 1)
                })
        
        # Check for bot-like patterns (all clicks at same minute)
        clicks = Click.query.filter_by(link_id=link_id).all()
        if len(clicks) > 10:
            minute_counts = defaultdict(int)
            for click in clicks[-50:]:
                minute_key = click.timestamp.strftime('%Y-%m-%d %H:%M')
                minute_counts[minute_key] += 1
            
            max_per_minute = max(minute_counts.values())
            if max_per_minute > 10:
                anomalies.append({
                    'type': 'bot_suspected',
                    'description': f'Suspicious burst of {max_per_minute} clicks in a single minute',
                    'severity': 'high'
                })
        
        # Check for single referrer dominance
        referrer_breakdown = self.get_referrer_breakdown(link_id)
        if referrer_breakdown:
            total = sum(referrer_breakdown.values())
            for referrer, count in referrer_breakdown.items():
                if count / total > 0.95 and total > 20:
                    anomalies.append({
                        'type': 'referrer_dominance',
                        'description': f'95%+ traffic from single source: {referrer}',
                        'severity': 'medium'
                    })
                    break
        
        return anomalies
    
    def get_all_links_summary(self, owner_id=None):
        """
        Get summary statistics for all links
        
        Args:
            owner_id: Optional owner ID filter
            
        Returns:
            dict: Aggregate statistics
        """
        query = Link.query
        if owner_id:
            query = query.filter_by(owner_id=owner_id)
        
        links = query.all()
        
        total_links = len(links)
        active_links = sum(1 for link in links if link.is_active)
        total_clicks = sum(link.click_count for link in links)
        
        # Get top performing links
        links_by_clicks = sorted(links, key=lambda l: l.click_count, reverse=True)
        top_links = [
            {
                'short_code': link.short_code,
                'title': link.title or link.short_code,
                'clicks': link.click_count
            }
            for link in links_by_clicks[:5]
        ]
        
        return {
            'total_links': total_links,
            'active_links': active_links,
            'expired_links': total_links - active_links,
            'total_clicks': total_clicks,
            'avg_clicks_per_link': round(total_clicks / max(total_links, 1), 1),
            'top_links': top_links
        }
    
    def export_click_data(self, link, format='csv'):
        """
        Export click data for a link
        
        Args:
            link: Link object or link_id
            format: 'csv' or 'json'
            
        Returns:
            str: Exported data
        """
        link_id = link.id if hasattr(link, 'id') else link
        
        clicks = Click.query.filter_by(link_id=link_id).order_by(
            Click.timestamp.desc()
        ).all()
        
        if format == 'json':
            import json
            data = [click.to_dict() for click in clicks]
            return json.dumps(data, indent=2)
        
        elif format == 'csv':
            import csv
            import io
            
            output = io.StringIO()
            writer = csv.writer(output)
            
            # Header
            writer.writerow([
                'ID', 'Timestamp', 'IP Address', 'Country', 'City',
                'Device Type', 'Browser', 'OS', 'Referrer', 'Redirected URL'
            ])
            
            # Data rows
            for click in clicks:
                writer.writerow([
                    click.id,
                    click.timestamp.isoformat(),
                    click.ip_address,
                    click.country,
                    click.city,
                    click.device_type,
                    click.browser,
                    click.os,
                    click.referrer,
                    click.redirected_url
                ])
            
            return output.getvalue()
        
        return None
    
    def get_realtime_stats(self, link, minutes=5):
        """
        Get real-time stats for the last N minutes
        
        Args:
            link: Link object or link_id
            minutes: Time window in minutes
            
        Returns:
            dict: Real-time statistics
        """
        link_id = link.id if hasattr(link, 'id') else link
        cutoff = datetime.utcnow() - timedelta(minutes=minutes)
        
        recent_clicks = Click.query.filter(
            Click.link_id == link_id,
            Click.timestamp >= cutoff
        ).all()
        
        # Group by minute
        minute_counts = defaultdict(int)
        for click in recent_clicks:
            minute_key = click.timestamp.strftime('%H:%M')
            minute_counts[minute_key] += 1
        
        return {
            'recent_clicks': len(recent_clicks),
            'clicks_per_minute': round(len(recent_clicks) / minutes, 1),
            'minute_breakdown': dict(sorted(minute_counts.items()))
        }