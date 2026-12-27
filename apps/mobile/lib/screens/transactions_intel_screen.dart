import 'package:material_ui/material_ui.dart';
import '../core/auth_controller.dart';
import '../core/format.dart';
import '../widgets/artha_widgets.dart';
import 'anomaly_tab_view.dart';

class TransactionsIntelScreen extends StatefulWidget {
  final AuthController auth;
  const TransactionsIntelScreen({super.key, required this.auth});

  @override
  State<TransactionsIntelScreen> createState() => _TransactionsIntelScreenState();
}

class _TransactionsIntelScreenState extends State<TransactionsIntelScreen> {
  int _tab = 0; // 0 = Transactions, 1 = SENTINEL, 2 = INTEL
  bool _loading = true;
  String? _error;
  List<dynamic> _transactions = const [];
  List<dynamic> _assessments = const [];
  List<dynamic> _intelFindings = const [];
  List<dynamic> _intelIndicators = const [];
  String _search = '';

  @override
  void initState() {
    super.initState();
    _load();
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
        widget.auth.api.request('/transactions?limit=50&offset=0', token: token),
        widget.auth.api.request('/risk/assessments', token: token),
        widget.auth.api.request('/intel/findings', token: token).catchError((_) => {'items': []}),
        widget.auth.api.request('/intel/indicators', token: token).catchError((_) => {'items': []}),
      ]);
      if (!mounted) return;
      final txRaw = results[0] as Map<String, dynamic>;
      final riskRaw = results[1];
      final intelRaw = results[2] as Map<String, dynamic>;
      final indRaw = results[3] as Map<String, dynamic>;
      setState(() {
        _transactions = (txRaw['items'] as List<dynamic>?) ?? const [];
        _assessments = riskRaw is Map<String, dynamic>
            ? (riskRaw['items'] as List<dynamic>? ?? const [])
            : (riskRaw as List<dynamic>? ?? const []);
        _intelFindings = (intelRaw['items'] as List<dynamic>?) ?? const [];
        _intelIndicators = (indRaw['items'] as List<dynamic>?) ?? const [];
        _loading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _error = e.toString();
        _loading = false;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    return Column(
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 12, 16, 8),
          child: SegmentedButton<int>(
            segments: const [
              ButtonSegment(value: 0, label: Text('Transactions')),
              ButtonSegment(value: 1, label: Text('SENTINEL')),
              ButtonSegment(value: 2, label: Text('INTEL')),
              ButtonSegment(value: 3, label: Text('Anomalies')),
            ],
            selected: {_tab},
            onSelectionChanged: (s) => setState(() => _tab = s.first),
          ),
        ),
        if (_tab == 0)
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 16),
            child: TextField(
              decoration: const InputDecoration(
                hintText: 'Search counterparty, merchant, or UPI ref...',
                prefixIcon: Icon(Icons.search, size: 18),
              ),
              onChanged: (v) => setState(() => _search = v.toLowerCase()),
            ),
          ),
        if (_tab == 1)
          const Padding(
            padding: EdgeInsets.symmetric(horizontal: 16, vertical: 4),
            child: Text(
              'Advisory heuristic risk scores only — not calibrated probabilities of fraud.',
              style: TextStyle(fontSize: 11, color: Color(0xFF92400E)),
            ),
          ),
        Expanded(
          child: _loading
              ? const LoadingPanel()
              : _error != null
                  ? Padding(padding: const EdgeInsets.all(16), child: ErrorPanel(message: _error!, onRetry: _load))
                  : _buildTabBody(),
        ),
      ],
    );
  }

  Widget _buildTabBody() {
    if (_tab == 0) {
      final filtered = _transactions.where((t) {
        if (_search.isEmpty) return true;
        final m = t as Map<String, dynamic>;
        final hay = '${m['counterparty'] ?? ''} ${m['merchant_name'] ?? ''} ${m['upi_reference'] ?? ''}'.toLowerCase();
        return hay.contains(_search);
      }).toList();
      if (filtered.isEmpty) return const EmptyPanel(title: 'No matching transactions');
      return ListView.builder(
        padding: const EdgeInsets.all(16),
        itemCount: filtered.length,
        itemBuilder: (_, i) {
          final tx = filtered[i] as Map<String, dynamic>;
          final amt = (tx['amount_minor'] as num?)?.toInt() ?? 0;
          return Card(
            margin: const EdgeInsets.only(bottom: 8),
            child: ListTile(
              title: Text(
                (tx['counterparty'] ?? tx['merchant_name'] ?? 'Counterparty').toString(),
                style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w600),
              ),
              subtitle: Text(
                '${tx['transaction_type'] ?? 'UPI'} · ${formatTimestamp(tx['occurred_at']?.toString())}',
                style: const TextStyle(fontSize: 11),
              ),
              trailing: Column(
                mainAxisAlignment: MainAxisAlignment.center,
                crossAxisAlignment: CrossAxisAlignment.end,
                children: [
                  Text(formatPaiseToInr(amt), style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 13)),
                  const SizedBox(height: 3),
                  StatusBadge(value: (tx['direction'] ?? '').toString()),
                ],
              ),
            ),
          );
        },
      );
    }

    if (_tab == 1) {
      if (_assessments.isEmpty) return const EmptyPanel(title: 'No SENTINEL risk assessments');
      return ListView.builder(
        padding: const EdgeInsets.all(16),
        itemCount: _assessments.length,
        itemBuilder: (_, i) {
          final a = _assessments[i] as Map<String, dynamic>;
          return Card(
            margin: const EdgeInsets.only(bottom: 8),
            child: ListTile(
              title: Text('Score: ${a['score']} (${a['score_type']})', style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w600)),
              subtitle: Text((a['explanation'] ?? a['detection_method'] ?? '').toString(), style: const TextStyle(fontSize: 11)),
              trailing: StatusBadge(value: (a['risk_level'] ?? '').toString()),
            ),
          );
        },
      );
    }

    if (_tab == 3) {
      return AnomalyTabView(
        auth: widget.auth,
        transactions: _transactions,
      );
    }

    if (_intelFindings.isEmpty && _intelIndicators.isEmpty) {
      return const EmptyPanel(title: 'No ARTHA INTEL findings or indicators');
    }
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        ..._intelFindings.map((item) {
          final f = item as Map<String, dynamic>;
          return Card(
            margin: const EdgeInsets.only(bottom: 8),
            child: ListTile(
              title: Text('${f['pattern_code']} · ${f['title']}', style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w600)),
              subtitle: Text(
                'Priority ${f['intel_score']} · ${(f['explanation'] ?? '').toString()}',
                style: const TextStyle(fontSize: 11),
              ),
              trailing: StatusBadge(value: (f['review_status'] ?? 'UNREVIEWED').toString()),
            ),
          );
        }),
        ..._intelIndicators.map((item) {
          final ind = item as Map<String, dynamic>;
          return Card(
            margin: const EdgeInsets.only(bottom: 8),
            child: ListTile(
              title: Text('${ind['protected_value']} (${ind['indicator_type']})', style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w600)),
              subtitle: Text(
                '${ind['source_name']} · ${ind['epistemic_class']}',
                style: const TextStyle(fontSize: 11),
              ),
              trailing: StatusBadge(value: (ind['verification_status'] ?? 'NEW').toString()),
            ),
          );
        }),
      ],
    );
  }
}
