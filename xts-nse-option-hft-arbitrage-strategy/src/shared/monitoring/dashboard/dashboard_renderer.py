"""
Dashboard Renderer
==================
Renders dashboard data in various formats (console, JSON, HTML).
"""

import json
from datetime import datetime
from typing import Dict, Any, List, Optional
from dataclasses import dataclass

from .dashboard_data import DashboardDataProvider, DashboardMetric


class DashboardRenderer:
    """
    Renders dashboard data for display

    Supports:
    - Console output with colors
    - JSON format
    - HTML format
    """

    # ANSI color codes
    COLORS = {
        'reset': '\033[0m',
        'bold': '\033[1m',
        'red': '\033[91m',
        'green': '\033[92m',
        'yellow': '\033[93m',
        'blue': '\033[94m',
        'magenta': '\033[95m',
        'cyan': '\033[96m',
        'white': '\033[97m',
        'bg_red': '\033[41m',
        'bg_green': '\033[42m',
        'bg_yellow': '\033[43m',
    }

    STATUS_COLORS = {
        'healthy': 'green',
        'degraded': 'yellow',
        'unhealthy': 'red',
        'unknown': 'magenta'
    }

    TREND_SYMBOLS = {
        'up': '↑',
        'down': '↓',
        'stable': '→'
    }

    def __init__(self, data_provider: DashboardDataProvider):
        self.data_provider = data_provider

    def _colorize(self, text: str, color: str) -> str:
        """Apply color to text"""
        if color in self.COLORS:
            return f"{self.COLORS[color]}{text}{self.COLORS['reset']}"
        return text

    def _format_status(self, status: str) -> str:
        """Format status with color"""
        color = self.STATUS_COLORS.get(status, 'white')
        return self._colorize(status.upper(), color)

    def _format_value(self, value: float, unit: str) -> str:
        """Format a value with unit"""
        if unit == 'bytes':
            if value >= 1024**3:
                return f"{value / 1024**3:.2f} GB"
            elif value >= 1024**2:
                return f"{value / 1024**2:.2f} MB"
            elif value >= 1024:
                return f"{value / 1024:.2f} KB"
            else:
                return f"{value:.0f} B"
        elif unit == 'percent':
            return f"{value:.1f}%"
        elif unit == 'ms':
            return f"{value:.2f} ms"
        elif unit == 'ops/sec':
            if value >= 1000000:
                return f"{value / 1000000:.2f}M ops/s"
            elif value >= 1000:
                return f"{value / 1000:.2f}K ops/s"
            else:
                return f"{value:.0f} ops/s"
        else:
            return f"{value:.2f} {unit}".strip()

    def render_console(self, include_metrics: bool = True) -> str:
        """Render dashboard to console format"""
        lines = []

        # Header
        now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        lines.append("")
        lines.append(self._colorize("=" * 60, 'cyan'))
        lines.append(self._colorize(f"  HFT SYSTEM MONITORING DASHBOARD", 'bold'))
        lines.append(self._colorize(f"  {now}", 'cyan'))
        lines.append(self._colorize("=" * 60, 'cyan'))
        lines.append("")

        # System Summary
        summary = self.data_provider.get_system_summary()
        overall = summary['overall_status']
        lines.append(self._colorize("SYSTEM STATUS", 'bold'))
        lines.append(f"  Overall: {self._format_status(overall)}")
        lines.append(f"  Components: {summary['healthy_count']} healthy, "
                    f"{summary['degraded_count']} degraded, "
                    f"{summary['unhealthy_count']} unhealthy")
        lines.append(f"  Average Uptime: {summary.get('average_uptime', 100):.1f}%")
        lines.append("")

        # Component Status
        components = self.data_provider.get_all_component_status()
        if components:
            lines.append(self._colorize("COMPONENTS", 'bold'))
            for name, comp in components.items():
                status = comp['status']
                uptime = comp['uptime_percent']
                message = comp['message'][:40] if comp['message'] else ""
                lines.append(f"  {name:20s} {self._format_status(status):15s} "
                           f"Uptime: {uptime:5.1f}%  {message}")
            lines.append("")

        # Key Metrics
        if include_metrics:
            lines.append(self._colorize("KEY METRICS", 'bold'))

            # Get some important metrics
            for category in ['latency', 'throughput', 'error', 'cpu', 'memory']:
                metrics = self.data_provider.get_top_metrics(category=category, limit=3)
                for m in metrics:
                    trend = self.TREND_SYMBOLS.get(m.trend, '')
                    value_str = self._format_value(m.value, m.unit)

                    status_color = {
                        'good': 'green',
                        'warning': 'yellow',
                        'critical': 'red'
                    }.get(m.status, 'white')

                    lines.append(f"  {m.name:35s} "
                               f"{self._colorize(value_str, status_color):>15s} "
                               f"{trend} ({m.change_percent:+.1f}%)")

            lines.append("")

        lines.append(self._colorize("-" * 60, 'cyan'))
        lines.append(f"  Last update: {summary.get('last_update', 'N/A')}")
        lines.append("")

        return '\n'.join(lines)

    def render_json(self, indent: int = 2) -> str:
        """Render dashboard to JSON format"""
        snapshot = self.data_provider.export_snapshot()

        # Convert datetime objects
        def serialize(obj):
            if hasattr(obj, 'isoformat'):
                return obj.isoformat()
            elif hasattr(obj, '__dict__'):
                return obj.__dict__
            return str(obj)

        return json.dumps(snapshot, default=serialize, indent=indent)

    def render_html(self) -> str:
        """Render dashboard to HTML format"""
        summary = self.data_provider.get_system_summary()
        components = self.data_provider.get_all_component_status()

        status_colors_html = {
            'healthy': '#28a745',
            'degraded': '#ffc107',
            'unhealthy': '#dc3545',
            'unknown': '#6c757d'
        }

        html = f"""
<!DOCTYPE html>
<html>
<head>
    <title>HFT Monitoring Dashboard</title>
    <style>
        body {{ font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; margin: 20px; background: #1a1a2e; color: #eee; }}
        .header {{ text-align: center; padding: 20px; background: #16213e; border-radius: 8px; margin-bottom: 20px; }}
        .summary {{ display: flex; justify-content: space-around; margin-bottom: 20px; }}
        .summary-card {{ background: #16213e; padding: 20px; border-radius: 8px; text-align: center; min-width: 150px; }}
        .summary-card h3 {{ margin: 0; font-size: 2em; }}
        .summary-card p {{ margin: 5px 0 0 0; color: #888; }}
        .components {{ background: #16213e; border-radius: 8px; padding: 20px; }}
        .component {{ display: flex; justify-content: space-between; padding: 10px; border-bottom: 1px solid #333; }}
        .component:last-child {{ border-bottom: none; }}
        .status {{ padding: 5px 10px; border-radius: 4px; font-weight: bold; }}
        .status-healthy {{ background: {status_colors_html['healthy']}; }}
        .status-degraded {{ background: {status_colors_html['degraded']}; color: #000; }}
        .status-unhealthy {{ background: {status_colors_html['unhealthy']}; }}
        .status-unknown {{ background: {status_colors_html['unknown']}; }}
        .timestamp {{ color: #666; font-size: 0.9em; margin-top: 20px; text-align: center; }}
    </style>
</head>
<body>
    <div class="header">
        <h1>HFT System Monitoring Dashboard</h1>
        <p>Real-time system health and performance metrics</p>
    </div>

    <div class="summary">
        <div class="summary-card">
            <h3 style="color: {status_colors_html.get(summary['overall_status'], '#fff')}">{summary['overall_status'].upper()}</h3>
            <p>Overall Status</p>
        </div>
        <div class="summary-card">
            <h3>{summary['healthy_count']}/{summary['total_count']}</h3>
            <p>Components Healthy</p>
        </div>
        <div class="summary-card">
            <h3>{summary.get('average_uptime', 100):.1f}%</h3>
            <p>Average Uptime</p>
        </div>
    </div>

    <div class="components">
        <h2>Component Status</h2>
"""

        for name, comp in components.items():
            status = comp['status']
            html += f"""
        <div class="component">
            <span>{name}</span>
            <span class="status status-{status}">{status.upper()}</span>
            <span>{comp['uptime_percent']:.1f}% uptime</span>
            <span>{comp['message'][:50]}</span>
        </div>
"""

        html += f"""
    </div>

    <div class="timestamp">
        Last updated: {summary.get('last_update', 'N/A')}
    </div>
</body>
</html>
"""
        return html

    def render_compact(self) -> str:
        """Render a compact one-line status"""
        summary = self.data_provider.get_system_summary()
        overall = summary['overall_status']

        status_emoji = {
            'healthy': '✓',
            'degraded': '!',
            'unhealthy': '✗',
            'unknown': '?'
        }

        emoji = status_emoji.get(overall, '?')
        return (f"[{emoji}] {overall.upper()} | "
                f"H:{summary['healthy_count']} D:{summary['degraded_count']} "
                f"U:{summary['unhealthy_count']} | "
                f"Uptime: {summary.get('average_uptime', 100):.1f}%")
