import 'dart:convert';

import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';
import '../core/api_client.dart';
import '../core/auth_controller.dart';
import '../core/format.dart';
import '../widgets/artha_widgets.dart';

class AnomalyTabView extends StatefulWidget {
  final AuthController auth;
  final List<dynamic> transactions;
  final int initialViewIndex;

  const AnomalyTabView({
    super.key,
    required this.auth,
    required this.transactions,
    this.initialViewIndex = 0,
  });

  @override
  State<AnomalyTabView> createState() => _AnomalyTabViewState();
}

class _AnomalyTabViewState extends State<AnomalyTabView> {
  static const _views = [
    'Overview',
    'Investigation',
    'Profile',
    '6 Factors',
    'Timeline',
    'Alerts',
    'Reports',
    'Feedback',
  ];

  static const _sixFactors = [
    ('amount', '1. Unusual Amount'),
    ('frequency', '2. Frequency & Burst'),
    ('beneficiary', '3. Beneficiary Activity'),
    ('timing', '4. Unusual Timing'),
    ('behavioral', '5. Behavioural Shift'),
    ('relationship', '6. Relationship & Movement'),
  ];

  int _viewIndex = 0;
  int _windowDays = 30;
  String _alertFilter = 'All';
  bool _loading = true;
  bool _busyRefresh = false;
  bool _busyAnalyze = false;
  bool _busyFeedback = false;
  String? _error;
  String? _statusMessage;

  Map<String, dynamic>? _health;
  Map<String, dynamic>? _baseline;
  List<dynamic> _history = const [];
  Map<String, dynamic>? _selectedAnalysis;
  String? _selectedTxId;
  String _scope = 'account';
  String _verdict = 'expected_activity';
  final _notesCtrl = TextEditingController();
  final List<Map<String, String>> _sessionFeedback = [];

  @override
  void initState() {
    super.initState();
    _viewIndex = widget.initialViewIndex.clamp(0, _views.length - 1);
    if (widget.transactions.isNotEmpty) {
      _selectedTxId = (widget.transactions.first as Map<String, dynamic>)['id']?.toString();
    }
    _load();
  }

  @override
  void dispose() {
    _notesCtrl.dispose();
    super.dispose();
  }

  String _friendlyError(Object err, String fallback) {
    if (err is ApiException) {
      if (err.statusCode == 401) return 'Session expired. Please sign in again.';
      if (err.statusCode == 403) {
        if (err.code == 'CONSENT_REVOKED' || err.code == 'CONSENT_REQUIRED') {
          return 'Active financial data consent is required for anomaly analysis.';
        }
        return 'Permission denied for this transaction or analysis.';
      }
      if (err.statusCode == 429) return 'Rate limit reached. Please wait and retry.';
      if (err.statusCode == 503) return 'Anomaly service temporarily unavailable.';
      return err.message;
    }
    return fallback;
  }

  Future<void> _load() async {
    final token = widget.auth.accessToken;
    if (token == null) return;
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final results = await Future.wait([
        widget.auth.api.request('/anomalies/health', token: token).catchError((_) => null),
        widget.auth.api.request('/anomalies/baseline', token: token),
        widget.auth.api.request('/anomalies/history?limit=30&offset=0', token: token),
      ]);
      if (!mounted) return;
      final histMap = results[2] as Map<String, dynamic>;
      final items = (histMap['items'] as List<dynamic>?) ?? const [];
      setState(() {
        _health = results[0] as Map<String, dynamic>?;
        _baseline = results[1] as Map<String, dynamic>?;
        _history = items;
        if (items.isNotEmpty && _selectedAnalysis == null) {
          _selectedAnalysis = items.first as Map<String, dynamic>;
        }
        _loading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _error = _friendlyError(e, 'Unable to load Transaction Intelligence.');
        _loading = false;
      });
    }
  }

  Future<void> _refreshBaseline() async {
    final token = widget.auth.accessToken;
    if (token == null) return;
    setState(() {
      _busyRefresh = true;
      _statusMessage = null;
    });
    try {
      final res = await widget.auth.api.request(
        '/anomalies/baseline/refresh',
        method: 'POST',
        token: token,
        body: {'window_days': _windowDays},
      );
      if (!mounted) return;
      setState(() {
        _baseline = res as Map<String, dynamic>;
        _statusMessage =
            'Baseline refreshed (${_baseline?['baseline_status']}, ${_baseline?['sample_count']} samples).';
      });
    } catch (e) {
      if (!mounted) return;
      setState(() => _statusMessage = _friendlyError(e, 'Baseline refresh failed.'));
    } finally {
      if (mounted) setState(() => _busyRefresh = false);
    }
  }

  Future<void> _analyzeTransaction([String? txOverride]) async {
    final token = widget.auth.accessToken;
    final txId = txOverride ?? _selectedTxId;
    if (token == null || txId == null) return;
    setState(() {
      _busyAnalyze = true;
      _statusMessage = null;
    });
    try {
      final res = await widget.auth.api.request(
        '/anomalies/analyze',
        method: 'POST',
        token: token,
        body: {
          'transaction_id': txId,
          'scope': _scope,
          'refresh_baseline': true,
        },
      ) as Map<String, dynamic>;
      if (!mounted) return;
      setState(() {
        _selectedAnalysis = res;
        _history = [res, ..._history.where((x) => (x as Map)['id'] != res['id'])];
        _statusMessage = 'Analysis completed: ${res['status']}.';
        _viewIndex = 1;
      });
      final updatedBase = await widget.auth.api
          .request('/anomalies/baseline', token: token)
          .catchError((_) => null);
      if (mounted && updatedBase is Map<String, dynamic>) {
        setState(() => _baseline = updatedBase);
      }
    } catch (e) {
      if (!mounted) return;
      setState(() => _statusMessage = _friendlyError(e, 'Anomaly analysis failed.'));
    } finally {
      if (mounted) setState(() => _busyAnalyze = false);
    }
  }

  Future<void> _selectAnalysis(Map<String, dynamic> item, {int? switchToView}) async {
    setState(() {
      _selectedAnalysis = item;
      if (switchToView != null) _viewIndex = switchToView;
    });
    final token = widget.auth.accessToken;
    if (token == null) return;
    try {
      final detail = await widget.auth.api.request('/anomalies/${item['id']}', token: token);
      if (mounted && detail is Map<String, dynamic>) {
        setState(() => _selectedAnalysis = detail);
      }
    } catch (_) {}
  }

  Future<void> _submitFeedback() async {
    final token = widget.auth.accessToken;
    final analysis = _selectedAnalysis;
    if (token == null || analysis == null) return;
    setState(() {
      _busyFeedback = true;
      _statusMessage = null;
    });
    try {
      final res = await widget.auth.api.request(
        '/anomalies/${analysis['id']}/feedback',
        method: 'POST',
        token: token,
        body: {
          'verdict': _verdict,
          if (_notesCtrl.text.trim().isNotEmpty) 'notes': _notesCtrl.text.trim(),
        },
      ) as Map<String, dynamic>;
      if (!mounted) return;
      _notesCtrl.clear();
      setState(() {
        _sessionFeedback.insert(0, {
          'id': (res['id'] ?? '').toString(),
          'verdict': _verdict,
          'analysisId': analysis['id'].toString(),
        });
        _statusMessage = 'Audited feedback recorded ($_verdict).';
      });
    } catch (e) {
      if (!mounted) return;
      setState(() => _statusMessage = _friendlyError(e, 'Feedback submission failed.'));
    } finally {
      if (mounted) setState(() => _busyFeedback = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    if (_loading) return const LoadingPanel();
    if (_error != null) {
      return Padding(
        padding: const EdgeInsets.all(16),
        child: ErrorPanel(message: _error!, onRetry: _load),
      );
    }

    return Column(
      children: [
        Container(
          margin: const EdgeInsets.fromLTRB(16, 4, 16, 6),
          padding: const EdgeInsets.all(10),
          decoration: BoxDecoration(
            color: const Color(0xFFE8F6FF),
            borderRadius: BorderRadius.circular(10),
            border: Border.all(color: const Color(0xFF3BA7F2).withValues(alpha: 0.4)),
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  const Expanded(
                    child: Text(
                      'ARTHA Transaction Intelligence (Model 2)',
                      overflow: TextOverflow.ellipsis,
                      style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: Color(0xFF0B3D91)),
                    ),
                  ),
                  if (_health != null) ...[
                    const SizedBox(width: 8),
                    Text(
                      '${_health?['model_version'] ?? ''}',
                      style: const TextStyle(fontSize: 10, color: Color(0xFF102344)),
                    ),
                  ],
                ],
              ),
              const SizedBox(height: 3),
              const Text(
                'Behavioral deviation signal only — never confirmed fraud. NORMAL is not a guarantee of safety.',
                style: TextStyle(fontSize: 10.5, color: Color(0xFF102344)),
              ),
            ],
          ),
        ),
        SizedBox(
          height: 38,
          child: ListView.separated(
            scrollDirection: Axis.horizontal,
            padding: const EdgeInsets.symmetric(horizontal: 16),
            itemCount: _views.length,
            separatorBuilder: (_, _) => const SizedBox(width: 6),
            itemBuilder: (_, idx) {
              final active = _viewIndex == idx;
              return ChoiceChip(
                label: Text(_views[idx], style: const TextStyle(fontSize: 11)),
                selected: active,
                selectedColor: const Color(0xFF0B3D91),
                labelStyle: TextStyle(
                  color: active ? Colors.white : const Color(0xFF102344),
                  fontWeight: FontWeight.w600,
                ),
                onSelected: (_) => setState(() => _viewIndex = idx),
              );
            },
          ),
        ),
        if (_statusMessage != null)
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 6, 16, 0),
            child: Container(
              width: double.infinity,
              padding: const EdgeInsets.all(8),
              decoration: BoxDecoration(
                color: const Color(0xFFECFDF5),
                borderRadius: BorderRadius.circular(8),
              ),
              child: Text(_statusMessage!, style: const TextStyle(fontSize: 11, color: Color(0xFF065F46))),
            ),
          ),
        Expanded(
          child: RefreshIndicator(
            onRefresh: _load,
            child: ListView(
              padding: const EdgeInsets.all(16),
              children: [_buildActiveView()],
            ),
          ),
        ),
      ],
    );
  }

  Widget _buildActiveView() {
    switch (_viewIndex) {
      case 0:
        return _buildOverview();
      case 1:
        return _buildInvestigation();
      case 2:
        return _buildProfile();
      case 3:
        return _buildSixFactors();
      case 4:
        return _buildTimeline();
      case 5:
        return _buildAlertsView();
      case 6:
        return _buildReportsView();
      default:
        return _buildFeedback();
    }
  }

  Widget _buildOverview() {
    final bStatus = (_baseline?['baseline_status'] ?? 'INSUFFICIENT_DATA').toString();
    final medianMinor = (_baseline?['median_amount_minor'] as num?)?.toInt() ?? 0;
    final anomCount = _history.where((h) {
      final st = (h as Map)['status'];
      return st == 'ANOMALOUS' || st == 'HIGHLY_ANOMALOUS';
    }).length;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const Text('Pipeline: Ingest -> Baseline -> 6 Factors -> Explain & Act',
            style: TextStyle(fontSize: 11, fontWeight: FontWeight.w600, color: Color(0xFF0B3D91))),
        const SizedBox(height: 8),
        Row(
          children: [
            Expanded(child: MetricCard(title: 'Analyses', value: '${_history.length}')),
            const SizedBox(width: 8),
            Expanded(child: MetricCard(title: 'Flagged', value: '$anomCount')),
          ],
        ),
        const SizedBox(height: 8),
        Row(
          children: [
            Expanded(child: MetricCard(title: 'Baseline', value: bStatus)),
            const SizedBox(width: 8),
            Expanded(child: MetricCard(title: 'Median', value: formatPaiseToInr(medianMinor))),
          ],
        ),
        const SizedBox(height: 10),
        if (widget.transactions.isNotEmpty)
          Card(
            child: Padding(
              padding: const EdgeInsets.all(12),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Text('Run Check', style: TextStyle(fontWeight: FontWeight.w700)),
                  const SizedBox(height: 8),
                  DropdownButtonFormField<String>(
                    initialValue: _selectedTxId,
                    isExpanded: true,
                    items: widget.transactions.map((raw) {
                      final tx = raw as Map<String, dynamic>;
                      final id = tx['id'].toString();
                      final amt = (tx['amount_minor'] as num?)?.toInt() ?? 0;
                      return DropdownMenuItem(
                        value: id,
                        child: Text(
                          '${formatPaiseToInr(amt)} · ${tx['direction']} · ${tx['counterparty'] ?? id.substring(0, 8)}',
                          overflow: TextOverflow.ellipsis,
                          style: const TextStyle(fontSize: 12),
                        ),
                      );
                    }).toList(),
                    onChanged: (v) => setState(() => _selectedTxId = v),
                  ),
                  const SizedBox(height: 8),
                  SegmentedButton<String>(
                    segments: const [
                      ButtonSegment(value: 'account', label: Text('Account')),
                      ButtonSegment(value: 'user', label: Text('User-Wide')),
                    ],
                    selected: {_scope},
                    onSelectionChanged: (s) => setState(() => _scope = s.first),
                  ),
                  const SizedBox(height: 8),
                  SizedBox(
                    width: double.infinity,
                    child: FilledButton(
                      onPressed: _busyAnalyze ? null : () => _analyzeTransaction(),
                      child: Text(_busyAnalyze ? 'Analysing...' : 'Analyse Behavioural Anomaly'),
                    ),
                  ),
                ],
              ),
            ),
          ),
        const SizedBox(height: 10),
        const Text('Recent Analyses', style: TextStyle(fontSize: 13, fontWeight: FontWeight.w700)),
        const SizedBox(height: 6),
        if (_history.isEmpty)
          const EmptyPanel(title: 'No anomaly analyses yet')
        else
          ..._history.take(5).map((raw) {
            final item = raw as Map<String, dynamic>;
            return Card(
              margin: const EdgeInsets.only(bottom: 8),
              child: ListTile(
                onTap: () => _selectAnalysis(item, switchToView: 1),
                title: Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    StatusBadge(value: (item['status'] ?? '').toString()),
                    Text(item['anomaly_score'] != null ? '${item['anomaly_score']}/100' : '—',
                        style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 12)),
                  ],
                ),
                subtitle: Text((item['summary_explanation'] ?? '').toString(),
                    maxLines: 2, overflow: TextOverflow.ellipsis, style: const TextStyle(fontSize: 11)),
              ),
            );
          }),
      ],
    );
  }

  Future<void> _submitQuickVerdict(String verdictValue) async {
    _verdict = verdictValue;
    await _submitFeedback();
  }

  Widget _buildInvestigation() {
    final a = _selectedAnalysis;
    if (a == null) return const EmptyPanel(title: 'Select or run an analysis first');
    final indicators = (a['indicators'] as List<dynamic>?) ?? const [];
    final txId = (a['transaction_id'] ?? '').toString();
    final shortRef = txId.length >= 6 ? txId.substring(0, 6).toUpperCase() : txId;
    final linkedTx = widget.transactions
        .whereType<Map<String, dynamic>>()
        .cast<Map<String, dynamic>?>()
        .firstWhere((t) => t?['id']?.toString() == txId, orElse: () => null);
    final amountMinor = (linkedTx?['amount_minor'] as num?)?.toInt();
    final scoreNum = double.tryParse((a['anomaly_score'] ?? '').toString());
    final scoreRatio = scoreNum == null ? 0.0 : (scoreNum.clamp(0, 100) / 100.0);

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Card(
          color: const Color(0xFFE8F6FF),
          child: Padding(
            padding: const EdgeInsets.all(14),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    Text(
                      shortRef.isEmpty ? 'Analysis Detail' : 'TXN-$shortRef',
                      style: const TextStyle(
                        fontWeight: FontWeight.w800,
                        color: Color(0xFF102344),
                      ),
                    ),
                    StatusBadge(value: (a['status'] ?? '').toString()),
                  ],
                ),
                if (amountMinor != null) ...[
                  const SizedBox(height: 6),
                  Text(
                    formatPaiseToInr(amountMinor),
                    style: const TextStyle(
                      fontSize: 22,
                      fontWeight: FontWeight.w800,
                      color: Color(0xFF0B3D91),
                    ),
                  ),
                ],
                const SizedBox(height: 8),
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    const Text(
                      'Deviation Index',
                      style: TextStyle(fontSize: 11, fontWeight: FontWeight.w600),
                    ),
                    Text(
                      a['anomaly_score'] != null ? '${a['anomaly_score']} / 100' : 'No Score',
                      style: const TextStyle(fontWeight: FontWeight.w800, color: Color(0xFF0B3D91)),
                    ),
                  ],
                ),
                const SizedBox(height: 6),
                LinearProgressIndicator(
                  value: scoreRatio,
                  minHeight: 8,
                  borderRadius: BorderRadius.circular(8),
                  backgroundColor: Colors.white,
                  color: scoreNum != null && scoreNum >= 60
                      ? const Color(0xFFDC4C55)
                      : const Color(0xFF3BA7F2),
                ),
                const SizedBox(height: 8),
                Text((a['summary_explanation'] ?? '').toString(), style: const TextStyle(fontSize: 12)),
                const SizedBox(height: 6),
                Text(
                  'Baseline: ${a['baseline_quality']} · Confidence: ${a['confidence_level']}',
                  style: const TextStyle(fontSize: 11, color: Color(0xFF102344)),
                ),
              ],
            ),
          ),
        ),
        const SizedBox(height: 10),
        Text('Why is this flagged? (${indicators.length})',
            style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w700)),
        const SizedBox(height: 6),
        if (indicators.isEmpty)
          const EmptyPanel(title: 'No behavioural deviation indicators triggered')
        else
          ...indicators.map((raw) {
            final ind = raw as Map<String, dynamic>;
            return Card(
              margin: const EdgeInsets.only(bottom: 8),
              child: ListTile(
                leading: const Icon(Icons.warning_amber_rounded, color: Color(0xFFDC4C55)),
                title: Text('${ind['indicator_code']} · ${ind['title']}',
                    style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700)),
                subtitle: Text((ind['explanation'] ?? '').toString(), style: const TextStyle(fontSize: 11)),
                trailing: StatusBadge(value: (ind['severity'] ?? '').toString()),
              ),
            );
          }),
        const SizedBox(height: 10),
        Row(
          children: [
            Expanded(
              child: OutlinedButton(
                onPressed: _busyFeedback ? null : () => _submitQuickVerdict('expected_activity'),
                child: const Text('Mark as Expected'),
              ),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: ElevatedButton(
                onPressed: _busyFeedback ? null : () => _submitQuickVerdict('suspicious'),
                child: const Text('Report'),
              ),
            ),
          ],
        ),
      ],
    );
  }

  Widget _buildProfile() {
    final bStatus = (_baseline?['baseline_status'] ?? 'INSUFFICIENT_DATA').toString();
    final samples = (_baseline?['sample_count'] as num?)?.toInt() ?? 0;
    final median = (_baseline?['median_amount_minor'] as num?)?.toInt() ?? 0;
    final mad = (_baseline?['mad_amount_minor'] as num?)?.toInt() ?? 0;
    final p90 = (_baseline?['p90_amount_minor'] as num?)?.toInt() ?? 0;
    final cps = (_baseline?['known_counterparties_count'] as num?)?.toInt() ?? 0;
    final channels = (_baseline?['channel_distribution'] as Map<String, dynamic>?) ?? const {};
    final hours = (_baseline?['active_hours_histogram'] as Map<String, dynamic>?) ?? const {};

    final selectedTx = widget.transactions
        .whereType<Map<String, dynamic>>()
        .cast<Map<String, dynamic>?>()
        .firstWhere((t) => t?['id']?.toString() == _selectedTxId, orElse: () => null);
    final selectedAmount = (selectedTx?['amount_minor'] as num?)?.toInt() ?? 0;
    final maxBar = [median, selectedAmount, 1].reduce((a, b) => a > b ? a : b);

    return Card(
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                const Text('Behavioural Profile', style: TextStyle(fontSize: 14, fontWeight: FontWeight.w700)),
                StatusBadge(value: bStatus),
              ],
            ),
            const SizedBox(height: 10),
            Row(
              children: [7, 30, 90].map((days) {
                final selected = _windowDays == days;
                return Padding(
                  padding: const EdgeInsets.only(right: 8),
                  child: ChoiceChip(
                    label: Text('${days}D'),
                    selected: selected,
                    onSelected: _busyRefresh
                        ? null
                        : (_) {
                            setState(() => _windowDays = days);
                            _refreshBaseline();
                          },
                  ),
                );
              }).toList(),
            ),
            const SizedBox(height: 8),
            Text('Typical Amount Range: ${formatPaiseToInr(median)} – ${formatPaiseToInr(p90)}',
                style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600)),
            Text('Samples: $samples · Known Beneficiaries: $cps · MAD: ${formatPaiseToInr(mad)}',
                style: const TextStyle(fontSize: 12)),
            if (hours.isNotEmpty)
              Text('Active Hours (IST): ${hours.keys.take(4).join(', ')}',
                  style: const TextStyle(fontSize: 12)),
            if (channels.isNotEmpty) ...[
              const SizedBox(height: 8),
              Wrap(
                spacing: 6,
                runSpacing: 6,
                children: channels.entries
                    .map((e) => Chip(label: Text('${e.key}: ${e.value}', style: const TextStyle(fontSize: 11))))
                    .toList(),
              ),
            ],
            const SizedBox(height: 12),
            const Text('Transaction Amount Pattern',
                style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700)),
            const SizedBox(height: 8),
            Row(
              crossAxisAlignment: CrossAxisAlignment.end,
              children: [
                Expanded(
                  child: Column(
                    children: [
                      Text(formatPaiseToInr(median),
                          style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w700)),
                      const SizedBox(height: 4),
                      Container(
                        height: (60 * (median / maxBar)).clamp(8.0, 60.0),
                        decoration: BoxDecoration(
                          color: const Color(0xFF3BA7F2),
                          borderRadius: BorderRadius.circular(6),
                        ),
                      ),
                      const SizedBox(height: 4),
                      const Text('Your Average', style: TextStyle(fontSize: 10)),
                    ],
                  ),
                ),
                const SizedBox(width: 16),
                Expanded(
                  child: Column(
                    children: [
                      Text(formatPaiseToInr(selectedAmount),
                          style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w700)),
                      const SizedBox(height: 4),
                      Container(
                        height: (60 * (selectedAmount / maxBar)).clamp(8.0, 60.0),
                        decoration: BoxDecoration(
                          color: selectedAmount > median * 2
                              ? const Color(0xFFDC4C55)
                              : const Color(0xFF0B3D91),
                          borderRadius: BorderRadius.circular(6),
                        ),
                      ),
                      const SizedBox(height: 4),
                      const Text('This Transaction', style: TextStyle(fontSize: 10)),
                    ],
                  ),
                ),
              ],
            ),
            const SizedBox(height: 12),
            SizedBox(
              width: double.infinity,
              child: OutlinedButton.icon(
                onPressed: _busyRefresh ? null : _refreshBaseline,
                icon: const Icon(Icons.refresh, size: 16),
                label: Text(_busyRefresh ? 'Refreshing...' : 'Refresh Baseline'),
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildSixFactors() {
    final a = _selectedAnalysis;
    if (a == null) return const EmptyPanel(title: 'Select an analysis to view all 6 factors');
    final indicators = (a['indicators'] as List<dynamic>?) ?? const [];
    final limitations = (a['limitations'] as List<dynamic>?) ?? const [];

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        ..._sixFactors.map((pair) {
          final hits = indicators.where((i) => (i as Map)['category'] == pair.$1).toList();
          return Card(
            margin: const EdgeInsets.only(bottom: 8),
            child: Padding(
              padding: const EdgeInsets.all(12),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      Text(pair.$2, style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w700, color: Color(0xFF0B3D91))),
                      Text('${hits.length} hit(s)', style: const TextStyle(fontSize: 11)),
                    ],
                  ),
                  if (hits.isEmpty)
                    const Padding(
                      padding: EdgeInsets.only(top: 4),
                      child: Text('No deviation triggered.', style: TextStyle(fontSize: 11, color: Colors.black54)),
                    )
                  else
                    ...hits.map((h) {
                      final m = h as Map<String, dynamic>;
                      return Padding(
                        padding: const EdgeInsets.only(top: 6),
                        child: Text('${m['indicator_code']}: ${m['explanation']}', style: const TextStyle(fontSize: 11)),
                      );
                    }),
                ],
              ),
            ),
          );
        }),
        if (limitations.isNotEmpty) ...[
          const SizedBox(height: 6),
          const Text('Limitations', style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700)),
          ...limitations.map((l) => Text('• $l', style: const TextStyle(fontSize: 11))),
        ],
      ],
    );
  }

  Widget _buildTimeline() {
    if (widget.transactions.isEmpty) return const EmptyPanel(title: 'No CONNECT transactions');
    return Column(
      children: widget.transactions.map((raw) {
        final tx = raw as Map<String, dynamic>;
        final amt = (tx['amount_minor'] as num?)?.toInt() ?? 0;
        return Card(
          margin: const EdgeInsets.only(bottom: 8),
          child: ListTile(
            title: Text(
              '${tx['counterparty'] ?? 'Counterparty'} · ${formatPaiseToInr(amt)}',
              style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700),
            ),
            subtitle: Text(
              '${tx['transaction_type'] ?? 'UPI'} · ${formatTimestamp(tx['occurred_at']?.toString())}',
              style: const TextStyle(fontSize: 11),
            ),
            trailing: TextButton(
              onPressed: _busyAnalyze ? null : () => _analyzeTransaction(tx['id'].toString()),
              child: const Text('Analyse', style: TextStyle(fontSize: 11)),
            ),
          ),
        );
      }).toList(),
    );
  }

  Widget _buildAlertsView() {
    final flagged = _history.whereType<Map<String, dynamic>>().where((item) {
      final st = (item['status'] ?? '').toString();
      if (_alertFilter == 'High') return st == 'HIGHLY_ANOMALOUS';
      if (_alertFilter == 'Medium') return st == 'ANOMALOUS';
      return st == 'HIGHLY_ANOMALOUS' || st == 'ANOMALOUS';
    }).toList();

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: ['All', 'High', 'Medium'].map((f) {
            return Padding(
              padding: const EdgeInsets.only(right: 8),
              child: ChoiceChip(
                label: Text(f),
                selected: _alertFilter == f,
                onSelected: (_) => setState(() => _alertFilter = f),
              ),
            );
          }).toList(),
        ),
        const SizedBox(height: 10),
        if (flagged.isEmpty)
          const EmptyPanel(title: 'No flagged anomalies for this filter')
        else
          ...flagged.map((item) => Card(
                margin: const EdgeInsets.only(bottom: 8),
                child: ListTile(
                  leading: const Icon(Icons.warning_amber_rounded, color: Color(0xFFDC4C55)),
                  title: Text((item['summary_explanation'] ?? '').toString(),
                      maxLines: 2, overflow: TextOverflow.ellipsis, style: const TextStyle(fontSize: 12)),
                  subtitle: Text(formatTimestamp(item['created_at']?.toString()),
                      style: const TextStyle(fontSize: 11)),
                  trailing: StatusBadge(value: (item['status'] ?? '').toString()),
                  onTap: () => _selectAnalysis(item, switchToView: 1),
                ),
              )),
      ],
    );
  }

  Widget _buildReportsView() {
    final reports = [
      ('Transaction Summary', '${widget.transactions.length} transactions (client-side export)', widget.transactions),
      ('Anomaly Report', '${_history.length} analysed events (client-side export)', _history),
      ('Behavioural Profile', 'Baseline status: ${_baseline?['baseline_status'] ?? 'INSUFFICIENT_DATA'}', _baseline ?? {}),
      ('Investigation Report', _selectedAnalysis?['id']?.toString() ?? 'No active analysis selected', _selectedAnalysis ?? {}),
    ];

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const Text(
          'Client-side summary exports derived from live backend responses:',
          style: TextStyle(fontSize: 11, color: Color(0xFF64748B)),
        ),
        const SizedBox(height: 8),
        ...reports.map((r) => Card(
              margin: const EdgeInsets.only(bottom: 8),
              child: ListTile(
                leading: const Icon(Icons.description_outlined, color: Color(0xFF0B3D91)),
                title: Text(r.$1, style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w700)),
                subtitle: Text(r.$2, style: const TextStyle(fontSize: 11)),
                trailing: IconButton(
                  tooltip: 'Copy JSON export',
                  icon: const Icon(Icons.download_outlined, color: Color(0xFF3BA7F2)),
                  onPressed: () {
                    Clipboard.setData(ClipboardData(text: jsonEncode(r.$3)));
                    setState(() => _statusMessage = '${r.$1} copied to clipboard (client-side export).');
                  },
                ),
              ),
            )),
      ],
    );
  }

  Widget _buildFeedback() {
    final a = _selectedAnalysis;
    if (a == null) return const EmptyPanel(title: 'Select an analysis first');
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Card(
          child: Padding(
            padding: const EdgeInsets.all(14),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text('Audited Feedback Centre', style: TextStyle(fontSize: 14, fontWeight: FontWeight.w700)),
                const SizedBox(height: 4),
                const Text(
                  'Stored for audit only; never auto-tunes detection rules.',
                  style: TextStyle(fontSize: 11, color: Colors.black54),
                ),
                const SizedBox(height: 10),
                DropdownButtonFormField<String>(
                  initialValue: _verdict,
                  items: const [
                    DropdownMenuItem(value: 'expected_activity', child: Text('Expected Activity')),
                    DropdownMenuItem(value: 'suspicious', child: Text('Suspicious')),
                    DropdownMenuItem(value: 'incorrect_context', child: Text('Incorrect Context')),
                  ],
                  onChanged: (v) => setState(() => _verdict = v ?? 'expected_activity'),
                ),
                const SizedBox(height: 8),
                TextField(
                  controller: _notesCtrl,
                  maxLength: 1000,
                  decoration: const InputDecoration(hintText: 'Optional context note...', isDense: true),
                ),
                const SizedBox(height: 8),
                SizedBox(
                  width: double.infinity,
                  child: FilledButton(
                    onPressed: _busyFeedback ? null : _submitFeedback,
                    child: Text(_busyFeedback ? 'Submitting...' : 'Submit Audited Feedback'),
                  ),
                ),
              ],
            ),
          ),
        ),
        if (_sessionFeedback.isNotEmpty) ...[
          const SizedBox(height: 10),
          const Text('Session Feedback Log', style: TextStyle(fontSize: 13, fontWeight: FontWeight.w700)),
          ..._sessionFeedback.map(
            (fb) => Card(
              child: ListTile(
                title: Text(fb['verdict'] ?? '', style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700)),
                subtitle: Text('Analysis ${fb['analysisId']}', style: const TextStyle(fontSize: 11)),
              ),
            ),
          ),
        ],
      ],
    );
  }
}
