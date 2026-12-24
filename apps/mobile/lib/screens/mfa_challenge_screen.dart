import 'package:material_ui/material_ui.dart';

import '../core/auth_controller.dart';
import '../core/theme.dart';
import '../widgets/artha_logo.dart';

enum _MfaInputMode { totp, recovery }

class MfaChallengeScreen extends StatefulWidget {
  final AuthController auth;
  final MfaChallengeState challenge;
  final String? identifier;

  const MfaChallengeScreen({
    super.key,
    required this.auth,
    required this.challenge,
    this.identifier,
  });

  @override
  State<MfaChallengeScreen> createState() => _MfaChallengeScreenState();
}

class _MfaChallengeScreenState extends State<MfaChallengeScreen> {
  _MfaInputMode _mode = _MfaInputMode.totp;
  final _codeCtrl = TextEditingController();
  bool _submitting = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    if (!widget.challenge.availableMethods.contains('totp') &&
        widget.challenge.availableMethods.contains('recovery_code')) {
      _mode = _MfaInputMode.recovery;
    }
  }

  @override
  void dispose() {
    _codeCtrl.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    final value = _codeCtrl.text.trim();
    if (value.isEmpty) {
      setState(() {
        _error = _mode == _MfaInputMode.totp
            ? 'Enter the 6-digit code from your authenticator app.'
            : 'Enter a single-use recovery code.';
      });
      return;
    }
    setState(() {
      _submitting = true;
      _error = null;
    });
    try {
      await widget.auth.completeMfaChallenge(
        challengeToken: widget.challenge.challengeToken,
        totpCode: _mode == _MfaInputMode.totp ? value : null,
        recoveryCode: _mode == _MfaInputMode.recovery ? value : null,
      );
      if (mounted) {
        Navigator.of(context).popUntil((route) => route.isFirst);
      }
    } catch (e) {
      if (mounted) {
        setState(() => _error = mapMobileAuthError(e));
      }
    } finally {
      if (mounted) {
        setState(() => _submitting = false);
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final supportsRecovery =
        widget.challenge.availableMethods.isEmpty ||
        widget.challenge.availableMethods.contains('recovery_code');

    return Scaffold(
      appBar: AppBar(
        title: const Text('Multi-Factor Verification'),
      ),
      body: SafeArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(20),
          child: Center(
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 440),
              child: Card(
                child: Padding(
                  padding: const EdgeInsets.all(20),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      const Center(child: ArthaLogo(size: 40)),
                      const SizedBox(height: 16),
                      Text(
                        'Verify your identity',
                        style: Theme.of(context).textTheme.headlineSmall,
                        textAlign: TextAlign.center,
                      ),
                      const SizedBox(height: 6),
                      Text(
                        widget.identifier != null && widget.identifier!.isNotEmpty
                            ? 'Additional verification is required for ${widget.identifier}.'
                            : 'Additional verification is required to complete sign-in.',
                        style: Theme.of(context).textTheme.bodySmall,
                        textAlign: TextAlign.center,
                      ),
                      const SizedBox(height: 18),
                      if (supportsRecovery) ...[
                        SegmentedButton<_MfaInputMode>(
                          segments: const [
                            ButtonSegment<_MfaInputMode>(
                              value: _MfaInputMode.totp,
                              label: Text('Authenticator App'),
                              icon: Icon(Icons.phonelink_lock_outlined),
                            ),
                            ButtonSegment<_MfaInputMode>(
                              value: _MfaInputMode.recovery,
                              label: Text('Recovery Code'),
                              icon: Icon(Icons.key_outlined),
                            ),
                          ],
                          selected: {_mode},
                          onSelectionChanged: (sel) {
                            setState(() {
                              _mode = sel.first;
                              _codeCtrl.clear();
                              _error = null;
                            });
                          },
                        ),
                        const SizedBox(height: 16),
                      ],
                      TextField(
                        controller: _codeCtrl,
                        keyboardType: _mode == _MfaInputMode.totp
                            ? TextInputType.number
                            : TextInputType.text,
                        autocorrect: false,
                        decoration: InputDecoration(
                          labelText: _mode == _MfaInputMode.totp
                              ? '6-digit Authenticator Code'
                              : 'Single-Use Recovery Code',
                          hintText: _mode == _MfaInputMode.totp
                              ? '123456'
                              : 'XXXX-XXXX-XXXX',
                          prefixIcon: Icon(
                            _mode == _MfaInputMode.totp
                                ? Icons.pin_outlined
                                : Icons.vpn_key_outlined,
                          ),
                        ),
                        onSubmitted: (_) => _submit(),
                      ),
                      if (_error != null) ...[
                        const SizedBox(height: 12),
                        Container(
                          padding: const EdgeInsets.all(10),
                          decoration: BoxDecoration(
                            color: ArthaColors.danger.withValues(alpha: 0.08),
                            borderRadius: BorderRadius.circular(10),
                            border: Border.all(
                              color: ArthaColors.danger.withValues(alpha: 0.35),
                            ),
                          ),
                          child: Text(
                            _error!,
                            style: const TextStyle(
                              color: ArthaColors.danger,
                              fontSize: 13,
                            ),
                          ),
                        ),
                      ],
                      const SizedBox(height: 18),
                      ElevatedButton(
                        onPressed: _submitting ? null : _submit,
                        child: _submitting
                            ? const SizedBox(
                                width: 18,
                                height: 18,
                                child: CircularProgressIndicator(
                                  strokeWidth: 2,
                                  color: Colors.white,
                                ),
                              )
                            : const Text('Verify & Sign In'),
                      ),
                    ],
                  ),
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}
