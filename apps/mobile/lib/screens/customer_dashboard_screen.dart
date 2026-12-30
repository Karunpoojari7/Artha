import 'package:material_ui/material_ui.dart';

import '../core/auth_controller.dart';
import '../core/format.dart';
import '../core/theme.dart';
import '../widgets/artha_logo.dart';
import '../widgets/artha_widgets.dart';
import '../widgets/scam_detector_widgets.dart';
import 'anomaly_tab_view.dart';
import 'connections_consents_screen.dart';
import 'notifications_screen.dart';
import 'scam_detector_screen.dart';
import 'scam_result_screen.dart';
import 'security_settings_screen.dart';
import 'transactions_intel_screen.dart';

class CustomerDashboardScreen extends StatefulWidget {
  final AuthController auth;
  const CustomerDashboardScreen({super.key, required this.auth});

  @override
  State<CustomerDashboardScreen> createState() =>
      _CustomerDashboardScreenState();
}

class _CustomerDashboardScreenState extends State<CustomerDashboardScreen> {
  int _navIndex = 0; // 0: Home, 1: Protect, 2: Learn, 3: Account
  String _mode = 'message'; // url | message
  final _urlCtrl = TextEditingController();
  final _msgCtrl = TextEditingController();

  bool _loadingOverview = true;
  bool _submitting = false;
  bool _openingScan = false;
  String? _scanError;
  List<dynamic> _history = const [];
  List<dynamic> _alerts = const [];
  int _unreadCount = 0;

  @override
  void initState() {
    super.initState();
    _loadOverview();
  }

  @override
  void dispose() {
    _urlCtrl.dispose();
    _msgCtrl.dispose();
    super.dispose();
  }

  Future<void> _loadOverview() async {
    final token = widget.auth.accessToken;
    if (token == null) return;
    setState(() => _loadingOverview = true);
    try {
      final results = await Future.wait([
        widget.auth.api.request('/scam-analysis/history?limit=10', token: token).catchError((_) => const {}),
        widget.auth.api.request('/alerts', token: token).catchError((_) => const []),
        widget.auth.api.request('/notifications', token: token).catchError((_) => const []),
      ]);
      if (!mounted) return;
      List<dynamic> extractList(dynamic payload) {
        if (payload is List<dynamic>) return payload;
        if (payload is Map<String, dynamic> && payload['items'] is List<dynamic>) {
          return payload['items'] as List<dynamic>;
        }
        return const [];
      }

      final notifs = extractList(results[2]);
      final unread = notifs.where((n) => n is Map && n['is_read'] != true).length;

      setState(() {
        _history = extractList(results[0]);
        _alerts = extractList(results[1]);
        _unreadCount = unread;
        _loadingOverview = false;
      });
    } catch (_) {
      if (!mounted) return;
      setState(() => _loadingOverview = false);
    }
  }

  Future<void> _runScan() async {
    final token = widget.auth.accessToken;
    if (token == null || _submitting) return;
    final raw = _mode == 'url' ? _urlCtrl.text.trim() : _msgCtrl.text.trim();
    if ((_mode == 'url' && raw.length < 4) || (_mode == 'message' && raw.length < 3)) {
      setState(() {
        _scanError = _mode == 'url'
            ? 'Enter a valid URL (minimum 4 characters).'
            : 'Enter a message to analyse (minimum 3 characters).';
      });
      return;
    }

    setState(() {
      _submitting = true;
      _scanError = null;
    });
    try {
      final path = _mode == 'url' ? '/scam-analysis/url' : '/scam-analysis/message';
      final body = _mode == 'url'
          ? {'url': raw, 'context_source': 'manual_input', 'include_threat_intel': true}
          : {'message_text': raw, 'channel': 'sms', 'include_threat_intel': true};
      final res = await widget.auth.api.request(path, method: 'POST', token: token, body: body);
      if (!mounted) return;
      setState(() => _submitting = false);
      await _loadOverview();
      if (!mounted) return;
      await Navigator.of(context).push(
        MaterialPageRoute<void>(
          builder: (_) => ScamResultScreen(
            auth: widget.auth,
            result: res as Map<String, dynamic>,
          ),
        ),
      );
    } catch (_) {
      if (!mounted) return;
      setState(() {
        _scanError = 'Unable to reach scam analysis service. Check your connection and try again.';
        _submitting = false;
      });
    }
  }

  Future<void> _openHistoryScan(String scanId) async {
    final token = widget.auth.accessToken;
    if (token == null || _openingScan) return;
    setState(() => _openingScan = true);
    try {
      final detail = await widget.auth.api.request(
        '/scam-analysis/scans/$scanId',
        token: token,
      );
      if (!mounted) return;
      setState(() => _openingScan = false);
      await Navigator.of(context).push(
        MaterialPageRoute<void>(
          builder: (_) => ScamResultScreen(
            auth: widget.auth,
            result: detail as Map<String, dynamic>,
          ),
        ),
      );
    } catch (_) {
      if (!mounted) return;
      setState(() => _openingScan = false);
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Unable to load scan details right now.')),
      );
    }
  }

  Widget _buildShortcutButton({
    required IconData icon,
    required String label,
    required VoidCallback onTap,
    int badgeCount = 0,
  }) {
    return Expanded(
      child: InkWell(
        borderRadius: BorderRadius.circular(14),
        onTap: onTap,
        child: Container(
          padding: const EdgeInsets.symmetric(vertical: 10),
          decoration: BoxDecoration(
            color: ArthaColors.surface,
            borderRadius: BorderRadius.circular(14),
            border: Border.all(color: ArthaColors.border),
          ),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Stack(
                clipBehavior: Clip.none,
                children: [
                  Container(
                    width: 36,
                    height: 36,
                    decoration: BoxDecoration(
                      color: const Color(0xFFEEF5FF),
                      borderRadius: BorderRadius.circular(10),
                    ),
                    child: Icon(icon, size: 20, color: ArthaColors.primary),
                  ),
                  if (badgeCount > 0)
                    Positioned(
                      right: -4,
                      top: -4,
                      child: Container(
                        padding: const EdgeInsets.symmetric(horizontal: 5, vertical: 1),
                        decoration: BoxDecoration(
                          color: ArthaColors.danger,
                          borderRadius: BorderRadius.circular(10),
                        ),
                        child: Text(
                          '$badgeCount',
                          style: const TextStyle(
                            color: Colors.white,
                            fontSize: 9,
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                      ),
                    ),
                ],
              ),
              const SizedBox(height: 6),
              Text(
                label,
                style: const TextStyle(
                  fontSize: 11,
                  fontWeight: FontWeight.w600,
                  color: ArthaColors.navy,
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _buildHomeBody() {
    final currentCtrl = _mode == 'url' ? _urlCtrl : _msgCtrl;
    final maxChars = _mode == 'url' ? 2048 : 500;
    final user = widget.auth.user;
    final greetingName =
        user?.displayName ?? user?.email ?? user?.phone ?? 'ARTHA Member';

    return RefreshIndicator(
      onRefresh: _loadOverview,
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          // Hero Banner matching reference Smartphone Screen 1
          Container(
            padding: const EdgeInsets.all(16),
            decoration: BoxDecoration(
              gradient: const LinearGradient(
                colors: [Color(0xFFDCEEFF), Color(0xFFF4F8FF)],
                begin: Alignment.topLeft,
                end: Alignment.bottomRight,
              ),
              borderRadius: BorderRadius.circular(18),
              border: Border.all(color: ArthaColors.border),
            ),
            child: Row(
              children: [
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        'Welcome, $greetingName',
                        style: const TextStyle(
                          fontSize: 11,
                          fontWeight: FontWeight.w700,
                          color: ArthaColors.primary,
                        ),
                      ),
                      const SizedBox(height: 2),
                      const Text(
                        'Stay Ahead of\nFinancial Scams',
                        style: TextStyle(
                          fontSize: 20,
                          height: 1.2,
                          fontWeight: FontWeight.w800,
                          color: ArthaColors.navy,
                        ),
                      ),
                      const SizedBox(height: 6),
                      const Text(
                        'Check links, messages and payment requests before you trust.',
                        style: TextStyle(
                          fontSize: 12,
                          color: ArthaColors.textSecondary,
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(width: 12),
                Container(
                  width: 64,
                  height: 64,
                  decoration: BoxDecoration(
                    gradient: const LinearGradient(
                      colors: [Color(0xFF3BA7F2), Color(0xFF0A58CA)],
                      begin: Alignment.topLeft,
                      end: Alignment.bottomRight,
                    ),
                    borderRadius: BorderRadius.circular(18),
                    boxShadow: [
                      BoxShadow(
                        color: ArthaColors.primary.withValues(alpha: 0.25),
                        blurRadius: 12,
                        offset: const Offset(0, 6),
                      ),
                    ],
                  ),
                  child: const Icon(Icons.verified_user, color: Colors.white, size: 34),
                ),
              ],
            ),
          ),

          const SizedBox(height: 14),

          // 4 Navigation Shortcuts
          Row(
            children: [
              _buildShortcutButton(
                icon: Icons.document_scanner_outlined,
                label: 'Scan',
                onTap: () => setState(() => _navIndex = 1),
              ),
              const SizedBox(width: 8),
              _buildShortcutButton(
                icon: Icons.history,
                label: 'History',
                onTap: _loadOverview,
              ),
              const SizedBox(width: 8),
              _buildShortcutButton(
                icon: Icons.notifications_active_outlined,
                label: 'Alerts',
                badgeCount: _alerts.length,
                onTap: () {
                  Navigator.of(context).push(
                    MaterialPageRoute<void>(
                      builder: (_) => NotificationsScreen(auth: widget.auth),
                    ),
                  );
                },
              ),
              const SizedBox(width: 8),
              _buildShortcutButton(
                icon: Icons.menu_book_outlined,
                label: 'Learn',
                onTap: () => setState(() => _navIndex = 2),
              ),
            ],
          ),

          const SizedBox(height: 16),

          // Check for Potential Scam Card
          Card(
            child: Padding(
              padding: const EdgeInsets.all(14),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  const Text(
                    'Check for Potential Scam',
                    style: TextStyle(
                      fontSize: 15,
                      fontWeight: FontWeight.w800,
                      color: ArthaColors.navy,
                    ),
                  ),
                  const SizedBox(height: 10),
                  SegmentedButton<String>(
                    style: SegmentedButton.styleFrom(
                      padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 8),
                      textStyle: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600),
                    ),
                    segments: const [
                      ButtonSegment(
                        value: 'url',
                        label: Text('Website URL'),
                        icon: Icon(Icons.link, size: 16),
                      ),
                      ButtonSegment(
                        value: 'message',
                        label: Text('Message / SMS'),
                        icon: Icon(Icons.sms_outlined, size: 16),
                      ),
                    ],
                    selected: {_mode},
                    onSelectionChanged: (s) => setState(() {
                      _mode = s.first;
                      _scanError = null;
                    }),
                  ),
                  const SizedBox(height: 12),
                  TextField(
                    controller: currentCtrl,
                    maxLines: _mode == 'url' ? 2 : 4,
                    maxLength: maxChars,
                    onChanged: (_) => setState(() {}),
                    decoration: InputDecoration(
                      hintText: _mode == 'url'
                          ? 'https://bank-verify.co/kyc'
                          : 'Paste suspicious SMS, WhatsApp, or email text...',
                      counterText: '${currentCtrl.text.length} / $maxChars',
                    ),
                  ),
                  if (_scanError != null) ...[
                    const SizedBox(height: 8),
                    Text(
                      _scanError!,
                      style: const TextStyle(color: ArthaColors.danger, fontSize: 12),
                    ),
                  ],
                  const SizedBox(height: 12),
                  ElevatedButton.icon(
                    onPressed: _submitting ? null : _runScan,
                    icon: _submitting
                        ? const SizedBox(
                            width: 16,
                            height: 16,
                            child: CircularProgressIndicator(
                              strokeWidth: 2,
                              color: Colors.white,
                            ),
                          )
                        : const Icon(Icons.verified_user_outlined, size: 18),
                    label: Text(_submitting ? 'Analysing...' : 'Analyse Now  ->'),
                  ),
                ],
              ),
            ),
          ),

          const SizedBox(height: 16),

          // Categorized Protection & Intelligence Hub
          const Text(
            'Protection & Intelligence Hub',
            style: TextStyle(
              fontSize: 15,
              fontWeight: FontWeight.w800,
              color: ArthaColors.navy,
            ),
          ),
          const SizedBox(height: 8),
          _buildHubCategoryCard(
            icon: Icons.shield_outlined,
            category: 'MODEL 1 · SCAM PROTECTION',
            title: 'URL & Message Scam Checker',
            subtitle:
                'Analyse suspicious links, SMS, WhatsApp text, and emails before trusting.',
            onTap: () => setState(() => _navIndex = 1),
          ),
          _buildHubCategoryCard(
            icon: Icons.query_stats_outlined,
            category: 'MODEL 2 · TRANSACTION INTELLIGENCE',
            title: 'Behavioural Anomaly Review',
            subtitle:
                'Inspect statistical deviations from your baseline. Unusual activity is not confirmed fraud, and NORMAL is not guaranteed safe.',
            onTap: _openModel2Anomalies,
          ),
          _buildHubCategoryCard(
            icon: Icons.radar_outlined,
            category: 'SENTINEL · RISK & ALERTS',
            title: 'Risk Alerts & Notifications',
            subtitle:
                'Review active security alerts and risk notifications for your account.',
            onTap: () {
              Navigator.of(context).push(
                MaterialPageRoute<void>(
                  builder: (_) => NotificationsScreen(auth: widget.auth),
                ),
              );
            },
          ),
          _buildHubCategoryCard(
            icon: Icons.security_outlined,
            category: 'ACCOUNT · SECURITY & SESSIONS',
            title: 'Passkeys, MFA & Active Sessions',
            subtitle:
                'Manage passkeys, authenticator TOTP, recovery codes, and signed-in devices.',
            onTap: () {
              Navigator.of(context).push(
                MaterialPageRoute<void>(
                  builder: (_) => SecuritySettingsScreen(auth: widget.auth),
                ),
              );
            },
          ),
          _buildHubCategoryCard(
            icon: Icons.account_balance_outlined,
            category: 'CONNECT · DATA & CONSENTS',
            title: 'Connections & Consents',
            subtitle:
                'Review connected sources, consent status, and revoke data access at any time.',
            onTap: () {
              Navigator.of(context).push(
                MaterialPageRoute<void>(
                  builder: (_) => ConnectionsConsentsScreen(auth: widget.auth),
                ),
              );
            },
          ),
          if (widget.auth.isAnalystOrAdmin)
            _buildHubCategoryCard(
              icon: Icons.admin_panel_settings_outlined,
              category: 'INTERNAL · ANALYST OPERATIONS',
              title: 'SENTINEL, INTEL & Transactions Console',
              subtitle:
                  'Internal analyst risk assessments, threat intel findings, and anomaly triage.',
              onTap: () {
                Navigator.of(context).push(
                  MaterialPageRoute<void>(
                    builder: (_) => Scaffold(
                      appBar: AppBar(title: const Text('Analyst Tx & INTEL')),
                      body: TransactionsIntelScreen(auth: widget.auth),
                    ),
                  ),
                );
              },
            ),

          const SizedBox(height: 16),

          // Recent Scans
          Card(
            child: Padding(
              padding: const EdgeInsets.all(14),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      const Text(
                        'Recent Scans',
                        style: TextStyle(
                          fontSize: 15,
                          fontWeight: FontWeight.w800,
                          color: ArthaColors.navy,
                        ),
                      ),
                      if (_openingScan)
                        const SizedBox(
                          width: 16,
                          height: 16,
                          child: CircularProgressIndicator(strokeWidth: 2),
                        ),
                    ],
                  ),
                  const SizedBox(height: 8),
                  if (_loadingOverview)
                    const LinearProgressIndicator()
                  else if (_history.isEmpty)
                    const Padding(
                      padding: EdgeInsets.symmetric(vertical: 8),
                      child: Text(
                        'No scans recorded yet. Submit a link or message above.',
                        style: TextStyle(fontSize: 12, color: ArthaColors.textSecondary),
                      ),
                    )
                  else
                    ..._history.take(5).map((item) {
                      final m = item as Map<String, dynamic>;
                      final scanId = m['scan_id']?.toString() ?? '';
                      final title = (m['normalized_host'] ??
                              m['redacted_preview'] ??
                              m['scan_type'])
                          .toString();
                      final createdAt = formatTimestamp(m['created_at']?.toString());
                      final level = (m['risk_level'] ?? 'inconclusive').toString();
                      return ListTile(
                        dense: true,
                        contentPadding: EdgeInsets.zero,
                        leading: CircleAvatar(
                          radius: 16,
                          backgroundColor: const Color(0xFFEEF5FF),
                          child: Icon(
                            m['scan_type'] == 'url'
                                ? Icons.link
                                : Icons.sms_outlined,
                            size: 16,
                            color: ArthaColors.primary,
                          ),
                        ),
                        title: Text(
                          title,
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: const TextStyle(
                            fontSize: 13,
                            fontWeight: FontWeight.w600,
                            color: ArthaColors.navy,
                          ),
                        ),
                        subtitle: Text(
                          createdAt,
                          style: const TextStyle(
                            fontSize: 11,
                            color: ArthaColors.textSecondary,
                          ),
                        ),
                        trailing: RiskBadgePill(riskLevel: level),
                        onTap: scanId.isEmpty ? null : () => _openHistoryScan(scanId),
                      );
                    }),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildLearnBody() {
    const tips = [
      (
        'Never share OTPs or UPI PINs',
        'Banks and payment apps never ask for OTPs, PINs, or CVV over phone calls, SMS, or links.'
      ),
      (
        'Verify KYC & Account Block Alerts',
        'If you receive an urgent KYC suspension message, open your bank’s official app directly instead of clicking links.'
      ),
      (
        'Report Fraud Immediately',
        'Call the National Cyber Crime Helpline 1930 or report at cybercrime.gov.in if money or credentials are compromised.'
      ),
      (
        'Understand Negative Results',
        'A "No Known Indicators" result means common scam signals were not matched—it does not guarantee a link is legitimate.'
      ),
    ];

    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        const Text(
          'Fraud Awareness & Safe Guidance',
          style: TextStyle(
            fontSize: 18,
            fontWeight: FontWeight.w800,
            color: ArthaColors.navy,
          ),
        ),
        const SizedBox(height: 12),
        ...tips.map(
          (t) => Card(
            margin: const EdgeInsets.only(bottom: 10),
            child: ListTile(
              leading: const CircleAvatar(
                backgroundColor: Color(0xFFE8F8F5),
                child: Icon(Icons.shield_outlined, color: ArthaColors.success),
              ),
              title: Text(
                t.$1,
                style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w700),
              ),
              subtitle: Padding(
                padding: const EdgeInsets.only(top: 4),
                child: Text(t.$2, style: const TextStyle(fontSize: 12)),
              ),
            ),
          ),
        ),
      ],
    );
  }

  Widget _buildAccountBody() {
    final user = widget.auth.user;
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        Card(
          child: ListTile(
            leading: const CircleAvatar(
              backgroundColor: Color(0xFFEEF5FF),
              child: Icon(Icons.person_outline, color: ArthaColors.primary),
            ),
            title: Text(
              user?.displayName ?? user?.email ?? user?.phone ?? 'ARTHA Member',
              style: const TextStyle(fontWeight: FontWeight.w700),
            ),
            subtitle: Text('Role: ${(user?.role ?? 'customer').toUpperCase()}'),
          ),
        ),
        const SizedBox(height: 12),
        Card(
          child: Column(
            children: [
              ListTile(
                leading: const Icon(Icons.security_outlined, color: ArthaColors.primary),
                title: const Text('Security & MFA Settings'),
                subtitle: const Text('Manage passkeys, authenticator app, and recovery codes'),
                trailing: const Icon(Icons.chevron_right),
                onTap: () {
                  Navigator.of(context).push(
                    MaterialPageRoute<void>(
                      builder: (_) => SecuritySettingsScreen(auth: widget.auth),
                    ),
                  );
                },
              ),
              const Divider(height: 1),
              ListTile(
                leading: const Icon(Icons.logout, color: ArthaColors.danger),
                title: const Text('Sign out'),
                onTap: () async {
                  final ok = await confirmActionDialog(
                    context,
                    title: 'Sign out',
                    body: 'Revoke refresh session and clear encrypted tokens?',
                    confirmLabel: 'Sign out',
                  );
                  if (ok) await widget.auth.logout();
                },
              ),
            ],
          ),
        ),
      ],
    );
  }

  void _openModel2Anomalies() {
    Navigator.of(context).push(
      MaterialPageRoute<void>(
        builder: (_) => Scaffold(
          appBar: AppBar(title: const Text('Transaction Intelligence')),
          body: AnomalyTabView(
            auth: widget.auth,
            transactions: const [],
          ),
        ),
      ),
    );
  }

  Widget _buildHubCategoryCard({
    required IconData icon,
    required String category,
    required String title,
    required String subtitle,
    required VoidCallback onTap,
  }) {
    return Card(
      margin: const EdgeInsets.only(bottom: 10),
      child: ListTile(
        leading: Container(
          width: 40,
          height: 40,
          decoration: BoxDecoration(
            color: const Color(0xFFEEF5FF),
            borderRadius: BorderRadius.circular(10),
          ),
          child: Icon(icon, color: ArthaColors.primary, size: 22),
        ),
        title: Text(
          category,
          style: const TextStyle(
            fontSize: 10,
            fontWeight: FontWeight.w800,
            letterSpacing: 0.6,
            color: ArthaColors.primary,
          ),
        ),
        subtitle: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const SizedBox(height: 2),
            Text(
              title,
              style: const TextStyle(
                fontSize: 14,
                fontWeight: FontWeight.w700,
                color: ArthaColors.navy,
              ),
            ),
            const SizedBox(height: 2),
            Text(
              subtitle,
              style: const TextStyle(
                fontSize: 12,
                color: ArthaColors.textSecondary,
              ),
            ),
          ],
        ),
        trailing: const Icon(Icons.chevron_right, color: ArthaColors.textSecondary),
        onTap: onTap,
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final pages = [
      _buildHomeBody(),
      ScamDetectorScreen(auth: widget.auth, embedded: true),
      _buildLearnBody(),
      _buildAccountBody(),
    ];

    return Scaffold(
      backgroundColor: ArthaColors.background,
      appBar: AppBar(
        leading: Builder(
          builder: (ctx) => IconButton(
            icon: const Icon(Icons.menu),
            tooltip: 'Menu',
            onPressed: () => Scaffold.of(ctx).openDrawer(),
          ),
        ),
        centerTitle: true,
        title: const Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            ArthaLogo(size: 24, darkBackground: false, showWordmark: false),
            SizedBox(width: 8),
            Flexible(
              child: Text(
                'ARTHA Protection',
                overflow: TextOverflow.ellipsis,
                style: TextStyle(
                  fontSize: 14,
                  fontWeight: FontWeight.w800,
                  color: ArthaColors.navy,
                ),
              ),
            ),
          ],
        ),
        actions: [
          Stack(
            children: [
              IconButton(
                icon: const Icon(Icons.notifications_none_outlined),
                tooltip: 'Notifications',
                onPressed: () {
                  Navigator.of(context).push(
                    MaterialPageRoute<void>(
                      builder: (_) => NotificationsScreen(auth: widget.auth),
                    ),
                  );
                },
              ),
              if (_unreadCount > 0)
                Positioned(
                  right: 8,
                  top: 8,
                  child: Container(
                    padding: const EdgeInsets.symmetric(horizontal: 5, vertical: 1),
                    decoration: BoxDecoration(
                      color: ArthaColors.danger,
                      borderRadius: BorderRadius.circular(10),
                    ),
                    child: Text(
                      '$_unreadCount',
                      style: const TextStyle(
                        color: Colors.white,
                        fontSize: 9,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                  ),
                ),
            ],
          ),
        ],
      ),
      drawer: Drawer(
        child: SafeArea(
          child: ListView(
            padding: EdgeInsets.zero,
            children: [
              const ListTile(
                leading: ArthaLogo(size: 28, darkBackground: false, showWordmark: false),
                title: Text('ARTHA', style: TextStyle(fontWeight: FontWeight.w800)),
                subtitle: Text('Financial Crime Intelligence'),
              ),
              const Divider(),
              const Padding(
                padding: EdgeInsets.fromLTRB(16, 8, 16, 4),
                child: Text(
                  'MODEL 1 · SCAM PROTECTION',
                  style: TextStyle(
                    fontSize: 10,
                    fontWeight: FontWeight.w800,
                    letterSpacing: 0.6,
                    color: ArthaColors.textSecondary,
                  ),
                ),
              ),
              ListTile(
                leading: const Icon(Icons.home_outlined),
                title: const Text('Home Hub'),
                onTap: () {
                  Navigator.pop(context);
                  setState(() => _navIndex = 0);
                },
              ),
              ListTile(
                leading: const Icon(Icons.shield_outlined),
                title: const Text('Scam Checker (URL & Message)'),
                onTap: () {
                  Navigator.pop(context);
                  setState(() => _navIndex = 1);
                },
              ),
              ListTile(
                leading: const Icon(Icons.menu_book_outlined),
                title: const Text('Safety & Scam Education'),
                onTap: () {
                  Navigator.pop(context);
                  setState(() => _navIndex = 2);
                },
              ),
              const Divider(),
              const Padding(
                padding: EdgeInsets.fromLTRB(16, 8, 16, 4),
                child: Text(
                  'MODEL 2 · TRANSACTION INTELLIGENCE',
                  style: TextStyle(
                    fontSize: 10,
                    fontWeight: FontWeight.w800,
                    letterSpacing: 0.6,
                    color: ArthaColors.textSecondary,
                  ),
                ),
              ),
              ListTile(
                leading: const Icon(Icons.query_stats_outlined),
                title: const Text('Transaction Anomalies'),
                onTap: () {
                  Navigator.pop(context);
                  _openModel2Anomalies();
                },
              ),
              const Divider(),
              const Padding(
                padding: EdgeInsets.fromLTRB(16, 8, 16, 4),
                child: Text(
                  'SENTINEL · RISK & ALERTS',
                  style: TextStyle(
                    fontSize: 10,
                    fontWeight: FontWeight.w800,
                    letterSpacing: 0.6,
                    color: ArthaColors.textSecondary,
                  ),
                ),
              ),
              ListTile(
                leading: const Icon(Icons.notifications_none_outlined),
                title: const Text('Risk & Notifications'),
                onTap: () {
                  Navigator.pop(context);
                  Navigator.of(context).push(
                    MaterialPageRoute<void>(
                      builder: (_) => NotificationsScreen(auth: widget.auth),
                    ),
                  );
                },
              ),
              if (widget.auth.isAnalystOrAdmin)
                ListTile(
                  leading: const Icon(Icons.radar_outlined),
                  title: const Text('Analyst Tx & INTEL Console'),
                  onTap: () {
                    Navigator.pop(context);
                    Navigator.of(context).push(
                      MaterialPageRoute<void>(
                        builder: (_) => Scaffold(
                          appBar: AppBar(title: const Text('Analyst Tx & INTEL')),
                          body: TransactionsIntelScreen(auth: widget.auth),
                        ),
                      ),
                    );
                  },
                ),
              const Divider(),
              const Padding(
                padding: EdgeInsets.fromLTRB(16, 8, 16, 4),
                child: Text(
                  'ACCOUNT & SESSIONS',
                  style: TextStyle(
                    fontSize: 10,
                    fontWeight: FontWeight.w800,
                    letterSpacing: 0.6,
                    color: ArthaColors.textSecondary,
                  ),
                ),
              ),
              ListTile(
                leading: const Icon(Icons.person_outline),
                title: const Text('Account Overview'),
                onTap: () {
                  Navigator.pop(context);
                  setState(() => _navIndex = 3);
                },
              ),
              ListTile(
                leading: const Icon(Icons.security_outlined),
                title: const Text('Security, MFA & Active Sessions'),
                onTap: () {
                  Navigator.pop(context);
                  Navigator.of(context).push(
                    MaterialPageRoute<void>(
                      builder: (_) => SecuritySettingsScreen(auth: widget.auth),
                    ),
                  );
                },
              ),
              ListTile(
                leading: const Icon(Icons.account_balance_outlined),
                title: const Text('Connections & Consents'),
                onTap: () {
                  Navigator.pop(context);
                  Navigator.of(context).push(
                    MaterialPageRoute<void>(
                      builder: (_) => ConnectionsConsentsScreen(auth: widget.auth),
                    ),
                  );
                },
              ),
            ],
          ),
        ),
      ),
      body: pages[_navIndex],
      bottomNavigationBar: NavigationBar(
        selectedIndex: _navIndex,
        onDestinationSelected: (idx) => setState(() => _navIndex = idx),
        destinations: const [
          NavigationDestination(
            icon: Icon(Icons.home_outlined),
            selectedIcon: Icon(Icons.home),
            label: 'Home',
          ),
          NavigationDestination(
            icon: Icon(Icons.shield_outlined),
            selectedIcon: Icon(Icons.shield),
            label: 'Protect',
          ),
          NavigationDestination(
            icon: Icon(Icons.menu_book_outlined),
            selectedIcon: Icon(Icons.menu_book),
            label: 'Learn',
          ),
          NavigationDestination(
            icon: Icon(Icons.person_outline),
            selectedIcon: Icon(Icons.person),
            label: 'Account',
          ),
        ],
      ),
    );
  }
}
