import 'package:material_ui/material_ui.dart';
import '../core/api_client.dart';
import '../core/auth_controller.dart';
import '../core/format.dart';
import '../widgets/artha_widgets.dart';

class AnomalyTabView extends StatefulWidget {
  final AuthController auth;
  final List<dynamic> transactions;

  const AnomalyTabView({
    super.key,
    required this.auth,
    required this.transactions,
  });

  @override
  State<AnomalyTabView> createState() => _AnomalyTabViewState();
}

class _AnomalyTabViewState extends State<AnomalyTabView> {
  bool _loading = true;
  bool _busyRefresh = false;
  bool _busyAnalyze = false;
  String? _error;
  String? _statusMessage;

  Map<String, dynamic>? _health;
  Map<String, dynamic>? _baseline;
  List<dynamic> _history = const [];
  String? _selectedTxId;
  String _scope = 'account';

  @override
  void initState() {
    super.initState();
    if (widget.transactions.isNotEmpty) {
      _selectedTxId = (widget.transactions.first as Map<String, dynamic>)['id']?.toString();
    }
    _load();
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
      setState(() {
        _health = results[0] as Map<String, dynamic>?;
        _baseline = results[1] as Map<String, dynamic>?;
        _history = (histMap['items'] as List<dynamic>?) ?? const [];
        _loading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _error = _friendlyError(e, 'Unable to load Model 2 anomaly data.');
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
        body: {'window_days': 90},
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

  Future<void> _analyzeSelected() async {
    final token = widget.auth.accessToken;
    final txId = _selectedTxId;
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
        _history = [res, ..._history.where((x) => (x as Map)['id'] != res['id'])];
        _statusMessage = 'Analysis completed: ${res['status']}.';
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

  Future<void> _openDetail(Map<String, dynamic> item) async {
    final token = widget.auth.accessToken;
    Map<String, dynamic> detail = item;
    if (token != null) {
      try {
        final fetched = await widget.auth.api.request(
          '/anomalies/${item['id']}',
          token: token,
        );
        if (fetched is Map<String, dynamic>) detail = fetched;
      } catch (_) {}
    }
    if (!mounted) return;
    await showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      builder: (_) => _AnomalyDetailSheet(auth: widget.auth, analysis: detail),
    );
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

    final bStatus = (_baseline?['baseline_status'] ?? 'INSUFFICIENT_DATA').toString();
    final sampleCount = (_baseline?['sample_count'] as num?)?.toInt() ?? 0;
    final medianMinor = (_baseline?['median_amount_minor'] as num?)?.toInt() ?? 0;
    final p90Minor = (_baseline?['p90_amount_minor'] as num?)?.toInt() ?? 0;

    return RefreshIndicator(
      onRefresh: _load,
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Container(
            padding: const EdgeInsets.all(12),
            decoration: BoxDecoration(
              color: const Color(0xFFE8F6FF),
              borderRadius: BorderRadius.circular(12),
              border: Border.all(color: const Color(0xFF3BA7F2).withValues(alpha: 0.4)),
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    const Text(
                      'Model 2 · Behavioral Anomaly',
                      style: TextStyle(
                        fontSize: 13,
                        fontWeight: FontWeight.w700,
                        color: Color(0xFF0B3D91),
                      ),
                    ),
                    if (_health != null)
                      Text(
                        '${_health?['model_version'] ?? ''}',
                        style: const TextStyle(fontSize: 11, color: Color(0xFF102344)),
                      ),
                  ],
                ),
                const SizedBox(height: 4),
                const Text(
                  'Measures deviation from your personal history. Unusual activity is not confirmed fraud, and NORMAL is not a guarantee of safety.',
                  style: TextStyle(fontSize: 11, color: Color(0xFF102344)),
                ),
              ],
            ),
          ),
          if (_statusMessage != null) ...[
            const SizedBox(height: 10),
            Container(
              padding: const EdgeInsets.all(10),
              decoration: BoxDecoration(
                color: const Color(0xFFECFDF5),
                borderRadius: BorderRadius.circular(8),
              ),
              child: Text(
                _statusMessage!,
                style: const TextStyle(fontSize: 12, color: Color(0xFF065F46)),
              ),
            ),
          ],
          const SizedBox(height: 12),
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
                        'Personal Baseline',
                        style: TextStyle(fontSize: 14, fontWeight: FontWeight.w700),
                      ),
                      StatusBadge(value: bStatus),
                    ],
                  ),
                  const SizedBox(height: 8),
                  Text(
                    'Samples: $sampleCount · Median: ${formatPaiseToInr(medianMinor)} · P90: ${formatPaiseToInr(p90Minor)}',
                    style: const TextStyle(fontSize: 12),
                  ),
                  if (bStatus == 'INSUFFICIENT_DATA') ...[
                    const SizedBox(height: 6),
                    const Text(
                      'At least 5 prior transactions are required before scoring.',
                      style: TextStyle(fontSize: 11, color: Color(0xFF0B3D91)),
                    ),
                  ],
                  const SizedBox(height: 10),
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
          ),
          const SizedBox(height: 10),
          if (widget.transactions.isNotEmpty)
            Card(
              child: Padding(
                padding: const EdgeInsets.all(14),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text(
                      'Analyze Transaction',
                      style: TextStyle(fontSize: 14, fontWeight: FontWeight.w700),
                    ),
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
                    const SizedBox(height: 10),
                    SizedBox(
                      width: double.infinity,
                      child: FilledButton(
                        onPressed: _busyAnalyze ? null : _analyzeSelected,
                        child: Text(_busyAnalyze ? 'Analyzing...' : 'Run Model 2 Check'),
                      ),
                    ),
                  ],
                ),
              ),
            ),
          const SizedBox(height: 12),
          Text(
            'Anomaly History (${_history.length})',
            style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w700),
          ),
          const SizedBox(height: 8),
          if (_history.isEmpty)
            const EmptyPanel(title: 'No anomaly analyses recorded yet')
          else
            ..._history.map((raw) {
              final item = raw as Map<String, dynamic>;
              final score = item['anomaly_score'];
              return Card(
                margin: const EdgeInsets.only(bottom: 8),
                child: ListTile(
                  onTap: () => _openDetail(item),
                  title: Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      StatusBadge(value: (item['status'] ?? '').toString()),
                      Text(
                        score != null ? '$score/100' : '—',
                        style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700),
                      ),
                    ],
                  ),
                  subtitle: Padding(
                    padding: const EdgeInsets.only(top: 6),
                    child: Text(
                      (item['summary_explanation'] ?? '').toString(),
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(fontSize: 11),
                    ),
                  ),
                ),
              );
            }),
        ],
      ),
    );
  }
}

class _AnomalyDetailSheet extends StatefulWidget {
  final AuthController auth;
  final Map<String, dynamic> analysis;

  const _AnomalyDetailSheet({required this.auth, required this.analysis});

  @override
  State<_AnomalyDetailSheet> createState() => _AnomalyDetailSheetState();
}

class _AnomalyDetailSheetState extends State<_AnomalyDetailSheet> {
  String _verdict = 'expected_activity';
  final _notesCtrl = TextEditingController();
  bool _submitting = false;
  String? _fbMsg;

  @override
  void dispose() {
    _notesCtrl.dispose();
    super.dispose();
  }

  Future<void> _submitFeedback() async {
    final token = widget.auth.accessToken;
    if (token == null) return;
    setState(() {
      _submitting = true;
      _fbMsg = null;
    });
    try {
      await widget.auth.api.request(
        '/anomalies/${widget.analysis['id']}/feedback',
        method: 'POST',
        token: token,
        body: {
          'verdict': _verdict,
          if (_notesCtrl.text.trim().isNotEmpty) 'notes': _notesCtrl.text.trim(),
        },
      );
      if (!mounted) return;
      setState(() => _fbMsg = 'Feedback recorded ($_verdict).');
      _notesCtrl.clear();
    } catch (e) {
      if (!mounted) return;
      setState(() => _fbMsg = e.toString());
    } finally {
      if (mounted) setState(() => _submitting = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final indicators = (widget.analysis['indicators'] as List<dynamic>?) ?? const [];
    final limitations = (widget.analysis['limitations'] as List<dynamic>?) ?? const [];

    return SafeArea(
      child: Padding(
        padding: EdgeInsets.fromLTRB(
          16,
          16,
          16,
          16 + MediaQuery.of(context).viewInsets.bottom,
        ),
        child: SingleChildScrollView(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            mainAxisSize: MainAxisSize.min,
            children: [
              Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  StatusBadge(value: (widget.analysis['status'] ?? '').toString()),
                  Text(
                    widget.analysis['anomaly_score'] != null
                        ? 'Index ${widget.analysis['anomaly_score']}/100'
                        : 'No Score',
                    style: const TextStyle(fontWeight: FontWeight.w700),
                  ),
                ],
              ),
              const SizedBox(height: 10),
              Text(
                (widget.analysis['summary_explanation'] ?? '').toString(),
                style: const TextStyle(fontSize: 12),
              ),
              const SizedBox(height: 12),
              Text(
                'Behavioral Indicators (${indicators.length})',
                style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w700),
              ),
              const SizedBox(height: 6),
              if (indicators.isEmpty)
                const Text('No deviation indicators triggered.', style: TextStyle(fontSize: 12))
              else
                ...indicators.map((raw) {
                  final ind = raw as Map<String, dynamic>;
                  return Card(
                    margin: const EdgeInsets.only(bottom: 6),
                    child: ListTile(
                      title: Text(
                        '${ind['category']} · ${ind['indicator_code']}',
                        style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700),
                      ),
                      subtitle: Text(
                        '${ind['title']}: ${ind['explanation']}',
                        style: const TextStyle(fontSize: 11),
                      ),
                      trailing: StatusBadge(value: (ind['severity'] ?? '').toString()),
                    ),
                  );
                }),
              if (limitations.isNotEmpty) ...[
                const SizedBox(height: 8),
                const Text(
                  'Limitations',
                  style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700),
                ),
                ...limitations.map(
                  (l) => Text('• $l', style: const TextStyle(fontSize: 11)),
                ),
              ],
              const Divider(height: 20),
              const Text(
                'Submit Audited Feedback',
                style: TextStyle(fontSize: 13, fontWeight: FontWeight.w700),
              ),
              const SizedBox(height: 6),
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
                decoration: const InputDecoration(
                  hintText: 'Optional context note...',
                  isDense: true,
                ),
              ),
              if (_fbMsg != null) ...[
                const SizedBox(height: 6),
                Text(_fbMsg!, style: const TextStyle(fontSize: 11, color: Color(0xFF0B3D91))),
              ],
              const SizedBox(height: 8),
              SizedBox(
                width: double.infinity,
                child: FilledButton(
                  onPressed: _submitting ? null : _submitFeedback,
                  child: Text(_submitting ? 'Submitting...' : 'Submit Feedback'),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
