"""Hand-written content for the synthetic company. Every person is fictional."""
from app.db.models import Category, ServiceState

FIRST_NAMES = ["Aisha", "Ben", "Carla", "Dmitri", "Elena", "Farid", "Grace", "Hugo"]
LAST_NAMES = ["Abbott", "Bianchi", "Castillo", "Dunn"]

DEPARTMENTS = {
    "Engineering": ["Software Engineer", "QA Engineer"],
    "Sales": ["Account Executive", "Sales Analyst"],
    "Finance": ["Accountant", "Financial Analyst"],
    "Human Resources": ["HR Partner", "Recruiter"],
}

DEVICE_MODELS = [
    ("Dell Latitude 7450", "Windows 11"),
    ("Lenovo ThinkPad T14", "Windows 11"),
    ("MacBook Pro 14", "macOS 26"),
]

SERVICES = [
    ("Email", ServiceState.OPERATIONAL, ""),
    ("VPN", ServiceState.DEGRADED, "Slow or dropped connections. Network team is investigating."),
    ("CRM", ServiceState.OPERATIONAL, ""),
    ("Single Sign-On", ServiceState.OPERATIONAL, ""),
    ("Printing", ServiceState.OUTAGE, "Print server is offline. Replacement in progress."),
]

# (slug, title, category, body)
ARTICLES = [
    (
        "account-lockout",
        "Account locked after failed sign-ins",
        Category.ACCESS,
        "Accounts lock after 5 failed sign-ins. Support can request an unlock, and a "
        "technician must approve it. Before signing in again, update saved passwords on "
        "phones and mail apps, which often cause repeat lockouts.",
    ),
    (
        "security-hold",
        "Account on security hold",
        Category.SECURITY,
        "A security hold means a possible compromise. Do not request an unlock. Escalate "
        "to a technician, who will verify the person's identity by phone.",
    ),
    (
        "password-expiry",
        "Changing an expiring password",
        Category.ACCESS,
        "Passwords expire every 90 days. On the company network or VPN, open the sign-in "
        "portal and choose Change password. Use at least 14 characters.",
    ),
    (
        "vpn-troubleshooting",
        "VPN is slow or will not connect",
        Category.NETWORK,
        "Check the VPN service status first. If it is operational, confirm the internet "
        "connection works, restart the VPN client, and approve the MFA prompt.",
    ),
    (
        "low-disk-space",
        "Freeing up disk space",
        Category.HARDWARE,
        "Under 10 GB free causes slowness and failed updates. Empty the recycle bin, run "
        "the system storage cleanup tool, and move large files to cloud storage.",
    ),
    (
        "printer-issues",
        "Printer not responding",
        Category.HARDWARE,
        "Check the Printing service status first. If it is operational, remove and re-add "
        "the printer, then print a test page.",
    ),
    (
        "software-request",
        "Requesting new software",
        Category.SOFTWARE,
        "Open a ticket with the software name and business reason. Paid software needs "
        "manager approval. Do not install software from unofficial sites.",
    ),
    (
        "phishing",
        "Reporting a suspicious email",
        Category.SECURITY,
        "Do not click links or open attachments. Use Report phishing in the mail app. If "
        "you entered your password, change it now and open a critical ticket.",
    ),
]

# (subject, description, category, resolution) for generated ticket history
PAST_ISSUES = [
    ("Cannot sign in", "Locked out after a password change.", Category.ACCESS,
     "Unlocked after technician approval. Updated the saved password on their phone."),
    ("VPN keeps dropping", "Disconnects every few minutes.", Category.NETWORK,
     "Updated the VPN client."),
    ("Laptop very slow", "Apps take minutes to open.", Category.HARDWARE,
     "Freed 40 GB of disk space."),
    ("Need a diagram tool", "Required for process maps.", Category.SOFTWARE,
     "Manager approved. License assigned."),
    ("Suspicious email", "Asks me to confirm my payroll details.", Category.SECURITY,
     "Confirmed phishing. Sender blocked."),
]
