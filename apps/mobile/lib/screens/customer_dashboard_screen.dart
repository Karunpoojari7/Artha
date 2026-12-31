import 'package:material_ui/material_ui.dart';

import '../core/auth_controller.dart';
import '../core/customer_router.dart';
import '../core/format.dart';
import '../core/theme.dart';
import '../widgets/artha_logo.dart';
import '../widgets/artha_widgets.dart';
import '../widgets/scam_detector_widgets.dart';
import 'anomaly_tab_view.dart';
import 'notifications_screen.dart';
import 'scam_result_screen.dart';

class CustomerDashboardScreen extends StatefulWidget {
  final AuthController auth;
  const CustomerDashboardScreen({super.key, required this.auth});

  @override
  State<CustomerDashboardScreen> createState() =>
      _CustomerDashboardScreenState();
}

class _CustomerDashboardScreenState extends State<CustomerDashboardScreen> {
  int _navIndex = 0; // 0: Home, 1: Transactions, 2: Intelligence, 3: Account
  String _txFilter = 'All'; // All | Anomalous | Normal
  String _txDirection = 'All'; // All | Debit | Credit
  String _txSearch = '';
  String _mode = 'message'; // url | message
  final _urlCtrl = TextEditingController();
  final _msgCtrl = TextEditingController();

  bool _loadingOverview = true;
  bool _submitting = false;
  bool _openingScan = false;
  String? _scanError;
  List<dynamic> _history = const [];
  List<dynamic> _alerts = const [];
  List<dynamic> _transactions = const [];
  List<dynamic> _anomalyHistory = const [];
  Map<String, dynamic>? _baseline;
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

  void _navigate(ArthaCustomerDestination destination) {
    openCustomerDestination(
      context,
      destination: destination,
      auth: widget.auth,
      transactions: _transactions,
      selectTab: (idx) => setState(() => _navIndex = idx),
      educationBuilder: (_) => _buildLearnBody(),
    );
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
        widget.auth.api.request('/transactions?limit=30&offset=0', token: token).catchError((_) => const {}),
        widget.auth.api.request('/anomalies/history?limit=30&offset=0', token: token).catchError((_) => const {}),
        widget.auth.api.request('/anomalies/baseline', token: token).catchError((_) => null),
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
      final baseRaw = results[5];

      setState(() {
        _history = extractList(results[0]);
        _alerts = extractList(results[1]);
        _transactions = extractList(results[3]);
        _anomalyHistory = extractList(results[4]);
        _baseline = baseRaw is Map<String, dynamic> ? baseRaw : null;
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
          // Module 2 Transaction Intelligence Hero Banner
          Container(
            padding: const EdgeInsets.all(16),
            decoration: BoxDecoration(
              gradient: const LinearGradient(
                colors: [Color(0xFF0B3D91), Color(0xFF1976D2)],
                begin: Alignment.topLeft,
                end: Alignment.bottomRight,
              ),
              borderRadius: BorderRadius.circular(18),
              boxShadow: [
                BoxShadow(
                  color: const Color(0xFF0B3D91).withValues(alpha: 0.22),
                  blurRadius: 14,
                  offset: const Offset(0, 6),
                ),
              ],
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
                          color: Color(0xFF7FE7D6),
                        ),
                      ),
                      const SizedBox(height: 2),
                      const Text(
                        'Transaction Intelligence',
                        style: TextStyle(
                          fontSize: 20,
                          height: 1.2,
                          fontWeight: FontWeight.w800,
                          color: Colors.white,
                        ),
                      ),
                      const SizedBox(height: 6),
                      const Text(
                        'Detect, investigate and understand unusual behavioral activity.',
                        style: TextStyle(
                          fontSize: 12,
                          color: Color(0xFFDCEEFF),
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(width: 12),
                Container(
                  width: 60,
                  height: 60,
                  decoration: BoxDecoration(
                    color: Colors.white.withValues(alpha: 0.14),
                    borderRadius: BorderRadius.circular(16),
                    border: Border.all(
                      color: const Color(0xFF7FE7D6).withValues(alpha: 0.45),
                    ),
                  ),
                  child: const Icon(Icons.verified_user, color: Color(0xFF7FE7D6), size: 32),
                ),
              ],
            ),
          ),

          const SizedBox(height: 14),

          // 2x3 Quick Actions Grid (Primary top row, Secondary bottom row)
          Row(
            children: [
              Expanded(
                child: ArthaQuickActionCard(
                  icon: Icons.receipt_long_outlined,
                  label: 'Transactions',
                  prominent: true,
                  onTap: () => _navigate(ArthaCustomerDestination.transactions),
                ),
              ),
              const SizedBox(width: 8),
              Expanded(
                child: ArthaQuickActionCard(
                  icon: Icons.manage_search_outlined,
                  label: 'Investigation',
                  prominent: true,
                  onTap: () => _navigate(ArthaCustomerDestination.investigation),
                ),
              ),
              const SizedBox(width: 8),
              Expanded(
                child: ArthaQuickActionCard(
                  icon: Icons.bar_chart_outlined,
                  label: 'Behaviour',
                  prominent: true,
                  onTap: () => _navigate(ArthaCustomerDestination.behaviourProfile),
                ),
              ),
            ],
          ),
          const SizedBox(height: 8),
          Row(
            children: [
              Expanded(
                child: ArthaQuickActionCard(
                  icon: Icons.notifications_active_outlined,
                  label: 'Alerts',
                  badgeCount: _alerts.length,
                  onTap: () => _navigate(ArthaCustomerDestination.alerts),
                ),
              ),
              const SizedBox(width: 8),
              Expanded(
                child: ArthaQuickActionCard(
                  icon: Icons.summarize_outlined,
                  label: 'Reports',
                  onTap: () => _navigate(ArthaCustomerDestination.reports),
                ),
              ),
              const SizedBox(width: 8),
              Expanded(
                child: ArthaQuickActionCard(
                  icon: Icons.document_scanner_outlined,
                  label: 'Scan',
                  onTap: () => _navigate(ArthaCustomerDestination.scamScanner),
                ),
              ),
            ],
          ),

          const SizedBox(height: 16),

          // Your Behavioral Summary Gauge Card (directly below 2x3 grid)
          _buildSummaryGaugeCard(),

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

  Widget _buildSummaryGaugeCard() {
    final scored = _anomalyHistory
        .whereType<Map<String, dynamic>>()
        .map((a) => double.tryParse((a['anomaly_score'] ?? '').toString()))
        .whereType<double>()
        .toList();
    final avgScore = scored.isEmpty
        ? null
        : (scored.reduce((a, b) => a + b) / scored.length).round();
    final baselineStatus = (_baseline?['baseline_status'] ?? 'INSUFFICIENT_DATA').toString();
    final progress = avgScore == null ? 0.0 : (avgScore.clamp(0, 100) / 100.0);

    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                const Expanded(
                  child: Text(
                    'Your Behavioral Summary',
                    style: TextStyle(
                      fontSize: 15,
                      fontWeight: FontWeight.w800,
                      color: ArthaColors.navy,
                    ),
                  ),
                ),
                const SizedBox(width: 8),
                StatusBadge(value: baselineStatus),
              ],
            ),
            const SizedBox(height: 10),
            Row(
              children: [
                Text(
                  avgScore != null ? '$avgScore / 100' : '— / 100',
                  style: const TextStyle(
                    fontSize: 22,
                    fontWeight: FontWeight.w800,
                    color: Color(0xFF0B3D91),
                  ),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: LinearProgressIndicator(
                    value: progress,
                    minHeight: 8,
                    borderRadius: BorderRadius.circular(8),
                    backgroundColor: const Color(0xFFE8F6FF),
                    color: avgScore != null && avgScore >= 60
                        ? ArthaColors.danger
                        : const Color(0xFF16A085),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 8),
            const Text(
              'Deviation index reflects statistical difference from your personal baseline — not confirmed fraud, and NORMAL does not guarantee safety.',
              style: TextStyle(fontSize: 11, color: ArthaColors.textSecondary),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildTransactionsTab() {
    final anomalyByTxId = <String, Map<String, dynamic>>{};
    for (final item in _anomalyHistory.whereType<Map<String, dynamic>>()) {
      final txId = (item['transaction_id'] ?? '').toString();
      if (txId.isNotEmpty && !anomalyByTxId.containsKey(txId)) {
        anomalyByTxId[txId] = item;
      }
    }

    final q = _txSearch.trim().toLowerCase();
    final filtered = _transactions.whereType<Map<String, dynamic>>().where((tx) {
      final anom = anomalyByTxId[(tx['id'] ?? '').toString()];
      final status = (anom?['status'] ?? 'NORMAL').toString();
      final isAnomalous = status == 'ANOMALOUS' || status == 'HIGHLY_ANOMALOUS';
      if (_txFilter == 'Anomalous' && !isAnomalous) return false;
      if (_txFilter == 'Normal' && isAnomalous) return false;

      final dir = (tx['direction'] ?? '').toString().toLowerCase();
      if (_txDirection == 'Debit' && dir != 'debit') return false;
      if (_txDirection == 'Credit' && dir != 'credit') return false;

      if (q.isNotEmpty) {
        final hay =
            '${tx['counterparty'] ?? ''} ${tx['transaction_type'] ?? ''} ${tx['id'] ?? ''}'
                .toLowerCase();
        if (!hay.contains(q)) return false;
      }
      return true;
    }).toList();

    return RefreshIndicator(
      onRefresh: _loadOverview,
      child: ListView(
        padding: const EdgeInsets.all(ArthaSpacing.lg),
        children: [
          const ArthaSectionHeader(
            title: 'Transactions',
            subtitle: 'Authorised account activity and Model 2 behavioral classifications.',
          ),
          const SizedBox(height: ArthaSpacing.md),
          TextField(
            decoration: const InputDecoration(
              hintText: 'Search merchant, UPI ID, or channel...',
              prefixIcon: Icon(Icons.search, size: 18),
              isDense: true,
            ),
            onChanged: (v) => setState(() => _txSearch = v),
          ),
          const SizedBox(height: ArthaSpacing.sm),
          SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            child: Row(
              children: [
                ...['All', 'Anomalous', 'Normal'].map((filter) {
                  return Padding(
                    padding: const EdgeInsets.only(right: 6),
                    child: ChoiceChip(
                      visualDensity: VisualDensity.compact,
                      label: Text(filter, style: const TextStyle(fontSize: 11.5)),
                      selected: _txFilter == filter,
                      onSelected: (_) => setState(() => _txFilter = filter),
                    ),
                  );
                }),
                const SizedBox(width: 6),
                ...['All', 'Debit', 'Credit'].map((dir) {
                  final label = dir == 'All' ? 'All Dir' : dir;
                  return Padding(
                    padding: const EdgeInsets.only(right: 6),
                    child: ChoiceChip(
                      visualDensity: VisualDensity.compact,
                      label: Text(label, style: const TextStyle(fontSize: 11.5)),
                      selected: _txDirection == dir,
                      onSelected: (_) => setState(() => _txDirection = dir),
                    ),
                  );
                }),
              ],
            ),
          ),
          const SizedBox(height: ArthaSpacing.md),
          if (_loadingOverview)
            const LinearProgressIndicator()
          else if (_transactions.isEmpty)
            Card(
              child: Padding(
                padding: const EdgeInsets.all(20),
                child: Column(
                  children: [
                    Container(
                      width: 52,
                      height: 52,
                      decoration: BoxDecoration(
                        color: ArthaColors.background,
                        borderRadius: BorderRadius.circular(14),
                      ),
                      child: const Icon(
                        Icons.account_balance_wallet_outlined,
                        color: ArthaColors.navy,
                        size: 26,
                      ),
                    ),
                    const SizedBox(height: 12),
                    const Text(
                      'No transactions yet.',
                      style: TextStyle(
                        fontSize: 15,
                        fontWeight: FontWeight.w800,
                        color: ArthaColors.textPrimary,
                      ),
                    ),
                    const SizedBox(height: 6),
                    const Text(
                      'Transactions appear after authorised account data is connected or imported.',
                      textAlign: TextAlign.center,
                      style: TextStyle(fontSize: 12, color: ArthaColors.textSecondary),
                    ),
                    const SizedBox(height: 14),
                    ElevatedButton.icon(
                      onPressed: () =>
                          _navigate(ArthaCustomerDestination.connectionsConsents),
                      icon: const Icon(Icons.link, size: 18),
                      label: const Text('Open CONNECT'),
                    ),
                  ],
                ),
              ),
            )
          else if (filtered.isEmpty)
            const EmptyPanel(
              title: 'No matching transactions',
              subtitle: 'Try clearing your search or filter selection.',
            )
          else
            ...filtered.map((tx) {
              final txId = (tx['id'] ?? '').toString();
              final anom = anomalyByTxId[txId];
              final status = (anom?['status'] ?? 'NORMAL').toString();
              final amount = (tx['amount_minor'] as num?)?.toInt() ?? 0;
              final counterparty =
                  (tx['counterparty'] ?? tx['transaction_type'] ?? 'Transaction').toString();
              final occurred = formatTimestamp(tx['occurred_at']?.toString());
              return ArthaTransactionTile(
                amountText: formatPaiseToInr(amount),
                title: counterparty,
                timestamp: occurred,
                status: status,
                isCredit: tx['direction'] == 'credit',
                onTap: () => _navigate(ArthaCustomerDestination.investigation),
              );
            }),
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
      padding: const EdgeInsets.all(ArthaSpacing.lg),
      children: [
        const ArthaSectionHeader(title: 'Profile'),
        const SizedBox(height: ArthaSpacing.sm),
        Card(
          child: ListTile(
            dense: true,
            leading: const CircleAvatar(
              backgroundColor: ArthaColors.background,
              child: Icon(Icons.person_outline, color: ArthaColors.navy),
            ),
            title: Text(
              user?.displayName ?? user?.email ?? user?.phone ?? 'ARTHA Member',
              style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 14),
            ),
            subtitle: Text(
              'Role: ${(user?.role ?? 'customer').toUpperCase()}',
              style: const TextStyle(fontSize: 11.5),
            ),
          ),
        ),
        const SizedBox(height: ArthaSpacing.lg),
        const ArthaSectionHeader(title: 'Financial connections & Security'),
        const SizedBox(height: ArthaSpacing.sm),
        Card(
          child: Column(
            children: [
              ListTile(
                dense: true,
                leading: const Icon(Icons.account_balance_outlined, color: ArthaColors.navy, size: 20),
                title: const Text('My Accounts', style: TextStyle(fontWeight: FontWeight.w600, fontSize: 13.5)),
                subtitle: const Text('Connected sources & consent management', style: TextStyle(fontSize: 11.5)),
                trailing: const Icon(Icons.chevron_right, size: 18),
                onTap: () => _navigate(ArthaCustomerDestination.connectionsConsents),
              ),
              const Divider(height: 1, color: ArthaColors.border),
              ListTile(
                dense: true,
                leading: const Icon(Icons.security_outlined, color: ArthaColors.navy, size: 20),
                title: const Text('Security & Login', style: TextStyle(fontWeight: FontWeight.w600, fontSize: 13.5)),
                subtitle: const Text('Passkeys, TOTP, recovery codes & Active Sessions', style: TextStyle(fontSize: 11.5)),
                trailing: const Icon(Icons.chevron_right, size: 18),
                onTap: () => _navigate(ArthaCustomerDestination.securitySettings),
              ),
              const Divider(height: 1, color: ArthaColors.border),
              ListTile(
                dense: true,
                leading: const Icon(Icons.tune_outlined, color: ArthaColors.navy, size: 20),
                title: const Text('Preferences', style: TextStyle(fontWeight: FontWeight.w600, fontSize: 13.5)),
                subtitle: const Text('Consent-gated behavioural intelligence & alerts', style: TextStyle(fontSize: 11.5)),
                trailing: const Icon(Icons.chevron_right, size: 18),
                onTap: () => _navigate(ArthaCustomerDestination.behaviourProfile),
              ),
            ],
          ),
        ),
        const SizedBox(height: ArthaSpacing.lg),
        const ArthaSectionHeader(title: 'Support & About'),
        const SizedBox(height: ArthaSpacing.sm),
        Card(
          child: Column(
            children: [
              ListTile(
                dense: true,
                leading: const Icon(Icons.menu_book_outlined, color: ArthaColors.navy, size: 20),
                title: const Text('Help & Support', style: TextStyle(fontWeight: FontWeight.w600, fontSize: 13.5)),
                subtitle: const Text('Fraud awareness & official reporting channels', style: TextStyle(fontSize: 11.5)),
                trailing: const Icon(Icons.chevron_right, size: 18),
                onTap: () => _navigate(ArthaCustomerDestination.education),
              ),
              const Divider(height: 1, color: ArthaColors.border),
              const ListTile(
                dense: true,
                leading: Icon(Icons.info_outline, color: ArthaColors.navy, size: 20),
                title: Text('About ARTHA', style: TextStyle(fontWeight: FontWeight.w600, fontSize: 13.5)),
                subtitle: Text('ARTHA Financial Crime Intelligence · Model 1 & Model 2', style: TextStyle(fontSize: 11.5)),
              ),
              const Divider(height: 1, color: ArthaColors.border),
              ListTile(
                dense: true,
                leading: const Icon(Icons.logout, color: ArthaColors.danger, size: 20),
                title: const Text('Logout', style: TextStyle(fontWeight: FontWeight.w700, fontSize: 13.5, color: ArthaColors.danger)),
                onTap: () async {
                  final ok = await confirmActionDialog(
                    context,
                    title: 'Logout',
                    body: 'Revoke refresh session and clear encrypted tokens?',
                    confirmLabel: 'Logout',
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

  @override
  Widget build(BuildContext context) {
    final pages = [
      _buildHomeBody(),
      _buildTransactionsTab(),
      AnomalyTabView(auth: widget.auth, transactions: _transactions),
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
        backgroundColor: ArthaColors.surface,
        child: SafeArea(
          child: ListView(
            padding: const EdgeInsets.symmetric(vertical: 8),
            children: [
              ListTile(
                dense: true,
                leading: const ArthaLogo(size: 28, darkBackground: false, showWordmark: false),
                title: const Text('ARTHA', style: TextStyle(fontWeight: FontWeight.w800, fontSize: 15)),
                subtitle: const Text('Financial Crime Intelligence', style: TextStyle(fontSize: 11)),
                trailing: StatusBadge(value: (widget.auth.user?.role ?? 'customer').toUpperCase()),
              ),
              const Divider(height: 12, color: ArthaColors.border),
              const Padding(
                padding: EdgeInsets.fromLTRB(16, 4, 16, 2),
                child: Text('HOME & PROTECTION', style: TextStyle(fontSize: 10, fontWeight: FontWeight.w800, letterSpacing: 0.6, color: ArthaColors.textSecondary)),
              ),
              ListTile(
                dense: true,
                selected: _navIndex == 0,
                selectedTileColor: ArthaColors.background,
                leading: const Icon(Icons.home_outlined, size: 20),
                title: const Text('Home', style: TextStyle(fontSize: 13)),
                onTap: () {
                  Navigator.pop(context);
                  _navigate(ArthaCustomerDestination.home);
                },
              ),
              ListTile(
                dense: true,
                leading: const Icon(Icons.shield_outlined, size: 20),
                title: const Text('Scam Checker', style: TextStyle(fontSize: 13)),
                onTap: () {
                  Navigator.pop(context);
                  _navigate(ArthaCustomerDestination.scamScanner);
                },
              ),
              ListTile(
                dense: true,
                leading: const Icon(Icons.menu_book_outlined, size: 20),
                title: const Text('Safety & Education', style: TextStyle(fontSize: 13)),
                onTap: () {
                  Navigator.pop(context);
                  _navigate(ArthaCustomerDestination.education);
                },
              ),
              const Divider(height: 12, color: ArthaColors.border),
              const Padding(
                padding: EdgeInsets.fromLTRB(16, 4, 16, 2),
                child: Text('TRANSACTION INTELLIGENCE', style: TextStyle(fontSize: 10, fontWeight: FontWeight.w800, letterSpacing: 0.6, color: ArthaColors.textSecondary)),
              ),
              ListTile(
                dense: true,
                selected: _navIndex == 2,
                selectedTileColor: ArthaColors.background,
                leading: const Icon(Icons.query_stats_outlined, size: 20),
                title: const Text('Transaction Anomalies', style: TextStyle(fontSize: 13)),
                onTap: () {
                  Navigator.pop(context);
                  _navigate(ArthaCustomerDestination.intelligence);
                },
              ),
              ListTile(
                dense: true,
                leading: const Icon(Icons.manage_search_outlined, size: 20),
                title: const Text('Investigation', style: TextStyle(fontSize: 13)),
                onTap: () {
                  Navigator.pop(context);
                  _navigate(ArthaCustomerDestination.investigation);
                },
              ),
              ListTile(
                dense: true,
                leading: const Icon(Icons.bar_chart_outlined, size: 20),
                title: const Text('Behavioural Profile', style: TextStyle(fontSize: 13)),
                onTap: () {
                  Navigator.pop(context);
                  _navigate(ArthaCustomerDestination.behaviourProfile);
                },
              ),
              const Divider(height: 12, color: ArthaColors.border),
              const Padding(
                padding: EdgeInsets.fromLTRB(16, 4, 16, 2),
                child: Text('SECURITY & ACCOUNT', style: TextStyle(fontSize: 10, fontWeight: FontWeight.w800, letterSpacing: 0.6, color: ArthaColors.textSecondary)),
              ),
              ListTile(
                dense: true,
                leading: const Icon(Icons.notifications_none_outlined, size: 20),
                title: const Text('Risk & Notifications', style: TextStyle(fontSize: 13)),
                onTap: () {
                  Navigator.pop(context);
                  _navigate(ArthaCustomerDestination.alerts);
                },
              ),
              ListTile(
                dense: true,
                leading: const Icon(Icons.account_balance_outlined, size: 20),
                title: const Text('Connections & Consents', style: TextStyle(fontSize: 13)),
                onTap: () {
                  Navigator.pop(context);
                  _navigate(ArthaCustomerDestination.connectionsConsents);
                },
              ),
              ListTile(
                dense: true,
                leading: const Icon(Icons.security_outlined, size: 20),
                title: const Text('Security & Active Sessions', style: TextStyle(fontSize: 13)),
                onTap: () {
                  Navigator.pop(context);
                  _navigate(ArthaCustomerDestination.securitySettings);
                },
              ),
              if (widget.auth.isAnalystOrAdmin)
                ListTile(
                  dense: true,
                  leading: const Icon(Icons.radar_outlined, size: 20),
                  title: const Text('Analyst Tx & INTEL Console', style: TextStyle(fontSize: 13)),
                  onTap: () {
                    Navigator.pop(context);
                    _navigate(ArthaCustomerDestination.analystConsole);
                  },
                ),
            ],
          ),
        ),
      ),
      body: pages[_navIndex],
      bottomNavigationBar: NavigationBar(
        selectedIndex: _navIndex,
        indicatorColor: const Color(0xFFE8F6FF),
        onDestinationSelected: (idx) => setState(() => _navIndex = idx),
        destinations: const [
          NavigationDestination(
            icon: Icon(Icons.home_outlined),
            selectedIcon: Icon(Icons.home, color: Color(0xFF0B3D91)),
            label: 'Home',
          ),
          NavigationDestination(
            icon: Icon(Icons.receipt_long_outlined),
            selectedIcon: Icon(Icons.receipt_long, color: Color(0xFF0B3D91)),
            label: 'Transactions',
          ),
          NavigationDestination(
            icon: Icon(Icons.insights_outlined),
            selectedIcon: Icon(Icons.insights, color: Color(0xFF0B3D91)),
            label: 'Intelligence',
          ),
          NavigationDestination(
            icon: Icon(Icons.person_outline),
            selectedIcon: Icon(Icons.person, color: Color(0xFF0B3D91)),
            label: 'Account',
          ),
        ],
      ),
    );
  }
}
