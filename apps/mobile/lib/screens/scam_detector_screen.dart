import 'package:material_ui/material_ui.dart';

import '../core/auth_controller.dart';
import '../core/theme.dart';
import '../widgets/scam_detector_widgets.dart';
import 'scam_result_screen.dart';

class ScamDetectorScreen extends StatefulWidget {
  final AuthController auth;
  final bool embedded;
  const ScamDetectorScreen({
    super.key,
    required this.auth,
    this.embedded = false,
  });

  @override
  State<ScamDetectorScreen> createState() => _ScamDetectorScreenState();
}

class _ScamDetectorScreenState extends State<ScamDetectorScreen> {
  String _mode = 'url'; // url | message
  final _urlCtrl = TextEditingController();
  final _msgCtrl = TextEditingController();
  bool _submitting = false;
  bool _loadingHistory = false;
  String? _error;
  Map<String, dynamic>? _result;
  List<dynamic> _history = const [];
  String? _feedbackStatus;

  @override
  void initState() {
    super.initState();
    _loadHistory();
  }

  @override
  void dispose() {
    _urlCtrl.dispose();
    _msgCtrl.dispose();
    super.dispose();
  }

  Future<void> _loadHistory() async {
    final token = widget.auth.accessToken;
    if (token == null) return;
    setState(() => _loadingHistory = true);
    try {
      final res = await widget.auth.api
          .request('/scam-analysis/history?limit=10', token: token);
      if (!mounted) return;
      final items = res is Map<String, dynamic>
          ? (res['items'] as List<dynamic>? ?? const [])
          : const [];
      setState(() {
        _history = items;
        _loadingHistory = false;
      });
    } catch (_) {
      if (!mounted) return;
      setState(() => _loadingHistory = false);
    }
  }

  Future<void> _runScan() async {
    final token = widget.auth.accessToken;
    if (token == null || _submitting) return;
    final raw = _mode == 'url' ? _urlCtrl.text.trim() : _msgCtrl.text.trim();
    if ((_mode == 'url' && raw.length < 4) || (_mode == 'message' && raw.length < 3)) {
      setState(() {
        _error = _mode == 'url'
            ? 'Enter a valid URL (minimum 4 characters).'
            : 'Enter a message to analyse (minimum 3 characters).';
      });
      return;
    }

    setState(() {
      _submitting = true;
      _error = null;
      _feedbackStatus = null;
    });

    try {
      final path = _mode == 'url' ? '/scam-analysis/url' : '/scam-analysis/message';
      final body = _mode == 'url'
          ? {'url': raw, 'context_source': 'manual_input', 'include_threat_intel': true}
          : {'message_text': raw, 'channel': 'sms', 'include_threat_intel': true};
      final res = await widget.auth.api
          .request(path, method: 'POST', token: token, body: body);
      if (!mounted) return;
      setState(() {
        _result = res as Map<String, dynamic>;
        _submitting = false;
      });
      await _loadHistory();
    } catch (_) {
      if (!mounted) return;
      setState(() {
        _error = 'Unable to reach scam analysis service. Check your connection and try again.';
        _submitting = false;
      });
    }
  }

  Future<void> _sendFeedback(String label) async {
    final token = widget.auth.accessToken;
    final scanId = _result?['scan_id']?.toString();
    if (token == null || scanId == null) return;
    try {
      await widget.auth.api.request(
        '/scam-analysis/feedback',
        method: 'POST',
        token: token,
        body: {'scan_id': scanId, 'label': label},
      );
      if (!mounted) return;
      setState(() => _feedbackStatus = 'Feedback recorded ($label)');
    } catch (_) {
      if (!mounted) return;
      setState(() => _error = 'Unable to submit feedback right now.');
    }
  }

  @override
  Widget build(BuildContext context) {
    final rawLevel = (_result?['risk_level'] ?? '').toString();
    final riskLabel = formatRiskLevelLabel(rawLevel);
    final riskScore = (_result?['risk_score'] as num?)?.toInt() ?? 0;
    final uncertaintyStatement = _result?['uncertainty_statement']?.toString() ?? '';
    final indicators = (_result?['indicators'] as List<dynamic>?) ?? const [];
    final actions = (_result?['recommended_actions'] as List<dynamic>?) ?? const [];

    final bodyContent = ListView(
      padding: const EdgeInsets.all(16),
      children: [
        Card(
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                SegmentedButton<String>(
                  segments: const [
                    ButtonSegment(value: 'url', label: Text('Check URL'), icon: Icon(Icons.link)),
                    ButtonSegment(
                        value: 'message',
                        label: Text('Check Message'),
                        icon: Icon(Icons.sms_failed_outlined)),
                  ],
                  selected: {_mode},
                  onSelectionChanged: (s) => setState(() {
                    _mode = s.first;
                    _error = null;
                  }),
                ),
                const SizedBox(height: 16),
                if (_mode == 'url')
                  TextField(
                    controller: _urlCtrl,
                    maxLength: 2048,
                    decoration: const InputDecoration(
                      labelText: 'Suspicious URL',
                      hintText: 'https://example-kyc.com/login',
                    ),
                  )
                else
                  TextField(
                    controller: _msgCtrl,
                    maxLines: 4,
                    maxLength: 500,
                    decoration: const InputDecoration(
                      labelText: 'Suspicious SMS / WhatsApp / Email',
                      hintText: 'Paste suspicious message text...',
                    ),
                  ),
                if (_error != null) ...[
                  const SizedBox(height: 12),
                  Text(_error!, style: const TextStyle(color: ArthaColors.danger, fontSize: 12)),
                ],
                const SizedBox(height: 16),
                ElevatedButton(
                  onPressed: _submitting ? null : _runScan,
                  child: Text(_submitting ? 'Analysing...' : 'Run Scam Analysis'),
                ),
              ],
            ),
          ),
        ),
        if (_result != null) ...[
          const SizedBox(height: 16),
          Card(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      const Text('Assessment Result',
                          style: TextStyle(fontWeight: FontWeight.w700, fontSize: 15)),
                      Chip(label: Text('$riskLabel ($riskScore/100)')),
                    ],
                  ),
                  const SizedBox(height: 8),
                  RiskScoreBar(score: riskScore, riskLevel: rawLevel),
                  const SizedBox(height: 8),
                  Text(_result!['summary_explanation']?.toString() ?? ''),
                  if (uncertaintyStatement.isNotEmpty) ...[
                    const SizedBox(height: 8),
                    Container(
                      padding: const EdgeInsets.all(10),
                      decoration: BoxDecoration(
                        color: ArthaColors.backgroundSupporting,
                        borderRadius: BorderRadius.circular(10),
                        border: Border.all(color: ArthaColors.border),
                      ),
                      child: Text(
                        'Limitations: $uncertaintyStatement',
                        style: const TextStyle(fontSize: 12, color: ArthaColors.textSecondary),
                      ),
                    ),
                  ],
                  const SizedBox(height: 12),
                  Text('Detected Indicators (${indicators.length})',
                      style: const TextStyle(fontWeight: FontWeight.w600)),
                  const SizedBox(height: 6),
                  ...indicators.map(
                    (ind) => ExpandableIndicatorCard(indicator: ind as Map<String, dynamic>),
                  ),
                  const SizedBox(height: 8),
                  RecommendedActionBox(actions: actions, riskLevel: rawLevel),
                  const SizedBox(height: 10),
                  Wrap(
                    spacing: 8,
                    children: [
                      OutlinedButton(
                        onPressed: () => _sendFeedback('confirmed_scam'),
                        child: const Text('Confirm Scam'),
                      ),
                      OutlinedButton(
                        onPressed: () => _sendFeedback('false_positive'),
                        child: const Text('False Positive'),
                      ),
                      TextButton(
                        onPressed: () {
                          Navigator.of(context).push(
                            MaterialPageRoute<void>(
                              builder: (_) => ScamResultScreen(auth: widget.auth, result: _result!),
                            ),
                          );
                        },
                        child: const Text('Full Result View'),
                      ),
                    ],
                  ),
                  if (_feedbackStatus != null) ...[
                    const SizedBox(height: 8),
                    Text(_feedbackStatus!,
                        style: const TextStyle(color: ArthaColors.primary, fontSize: 12)),
                  ],
                ],
              ),
            ),
          ),
        ],
        const SizedBox(height: 16),
        Card(
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text('Recent Scan History',
                    style: TextStyle(fontWeight: FontWeight.w700, fontSize: 15)),
                const SizedBox(height: 8),
                if (_loadingHistory)
                  const LinearProgressIndicator()
                else if (_history.isEmpty)
                  const Text('No scans recorded yet.',
                      style: TextStyle(fontSize: 12, color: ArthaColors.textSecondary))
                else
                  ..._history.take(5).map((item) {
                    final m = item as Map<String, dynamic>;
                    final lvl = formatRiskLevelLabel((m['risk_level'] ?? '').toString());
                    return ListTile(
                      dense: true,
                      contentPadding: EdgeInsets.zero,
                      title: Text(
                          (m['normalized_host'] ?? m['redacted_preview'] ?? m['scan_type'])
                              .toString()),
                      trailing: Text('$lvl (${m['risk_score']})',
                          style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w600)),
                    );
                  }),
              ],
            ),
          ),
        ),
      ],
    );

    if (widget.embedded) {
      return bodyContent;
    }

    return Scaffold(
      backgroundColor: ArthaColors.background,
      appBar: AppBar(title: const Text('Scam Detector (Model 1)')),
      body: bodyContent,
    );
  }
}
