import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import '../core/auth_controller.dart';
import '../core/theme.dart';
import '../widgets/artha_logo.dart';
import 'mfa_challenge_screen.dart';
import 'otp_verification_screen.dart';

enum _AuthMethod { password, emailOtp }

class LoginScreen extends StatefulWidget {
  final AuthController auth;
  const LoginScreen({super.key, required this.auth});

  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> {
  _AuthMethod _method = _AuthMethod.password;

  final _identifierCtrl = TextEditingController();
  final _passwordCtrl = TextEditingController();
  final _emailOtpCtrl = TextEditingController();
  final _recoveryCodeCtrl = TextEditingController();

  bool _submitting = false;
  bool _passkeyLoading = false;
  bool _googleLoading = false;
  bool _showRecovery = false;
  bool _obscurePassword = true;
  String? _error;
  String? _googleStatus;
  String? _pendingGoogleBindingSecret;

  static const _oauthChannel = MethodChannel('in.artha.mobile/oauth');

  @override
  void initState() {
    super.initState();
    _oauthChannel.setMethodCallHandler((call) async {
      if (call.method == 'onOAuthCallback') {
        final uriStr = call.arguments?.toString() ?? '';
        await _handleGoogleCallbackUri(uriStr);
      }
    });
  }

  Future<void> _handleGoogleCallbackUri(String uriStr) async {
    final uri = Uri.tryParse(uriStr);
    if (uri == null || !mounted) return;
    final oauthError = uri.queryParameters['error'];
    if (oauthError != null && oauthError.isNotEmpty) {
      setState(() {
        _googleLoading = false;
        _googleStatus = null;
        _error = 'Google sign-in was cancelled or denied.';
      });
      return;
    }
    final code = uri.queryParameters['code'];
    final state = uri.queryParameters['state'];
    final bindingSecret = _pendingGoogleBindingSecret;
    if (code == null || state == null || bindingSecret == null) {
      setState(() {
        _googleLoading = false;
        _googleStatus = null;
        _error = 'Missing Google authorization code or binding secret.';
      });
      return;
    }
    setState(() {
      _googleLoading = true;
      _error = null;
      _googleStatus = 'Completing Google sign-in...';
    });
    try {
      final mfa = await widget.auth.completeGoogleOidc(
        code: code,
        state: state,
        bindingSecret: bindingSecret,
      );
      _pendingGoogleBindingSecret = null;
      if (!mounted) return;
      if (mfa != null) {
        await _openMfaChallenge(mfa, null);
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          _googleStatus = null;
          _error = mapMobileAuthError(e);
        });
      }
    } finally {
      if (mounted) setState(() => _googleLoading = false);
    }
  }

  @override
  void dispose() {
    _oauthChannel.setMethodCallHandler(null);
    _identifierCtrl.dispose();
    _passwordCtrl.dispose();
    _emailOtpCtrl.dispose();
    _recoveryCodeCtrl.dispose();
    super.dispose();
  }

  Future<void> _openMfaChallenge(MfaChallengeState challenge, String? id) async {
    if (!mounted) return;
    await Navigator.of(context).push(
      MaterialPageRoute<void>(
        builder: (_) => MfaChallengeScreen(
          auth: widget.auth,
          challenge: challenge,
          identifier: id,
        ),
      ),
    );
  }

  Future<void> _handlePasskeySignIn() async {
    setState(() {
      _passkeyLoading = true;
      _error = null;
      _googleStatus = null;
    });
    try {
      final id = _identifierCtrl.text.trim();
      final challenge = await widget.auth.loginWithPasskey(
        identifier: id.isNotEmpty ? id : null,
      );
      if (challenge != null) {
        await _openMfaChallenge(challenge, id.isNotEmpty ? id : null);
      }
    } catch (e) {
      if (mounted) {
        setState(() => _error = mapMobileAuthError(e));
      }
    } finally {
      if (mounted) setState(() => _passkeyLoading = false);
    }
  }

  Future<void> _submitPassword() async {
    final id = _identifierCtrl.text.trim();
    final pw = _passwordCtrl.text;
    if (id.isEmpty || pw.isEmpty) {
      setState(() => _error = 'Enter both your email address and password.');
      return;
    }
    setState(() {
      _submitting = true;
      _error = null;
    });
    try {
      final challenge = await widget.auth.login(id, pw);
      if (challenge != null) {
        await _openMfaChallenge(challenge, id);
      }
    } catch (e) {
      if (mounted) {
        setState(() => _error = mapMobileAuthError(e));
      }
    } finally {
      if (mounted) setState(() => _submitting = false);
    }
  }

  Future<void> _submitRecovery() async {
    final id = _identifierCtrl.text.trim();
    final pw = _passwordCtrl.text;
    final code = _recoveryCodeCtrl.text.trim();
    if (id.isEmpty || pw.isEmpty || code.isEmpty) {
      setState(() {
        _error = 'Enter identifier, password, and a single-use recovery code.';
      });
      return;
    }
    setState(() {
      _submitting = true;
      _error = null;
    });
    try {
      await widget.auth.recoverWithCode(
        identifier: id,
        password: pw,
        recoveryCode: code,
        revokeLostPasskeys: true,
      );
    } catch (e) {
      if (mounted) {
        setState(() => _error = mapMobileAuthError(e));
      }
    } finally {
      if (mounted) setState(() => _submitting = false);
    }
  }

  Future<void> _submitEmailOtp() async {
    final email = _emailOtpCtrl.text.trim();
    if (email.isEmpty || !email.contains('@')) {
      setState(() => _error = 'Enter a valid email address.');
      return;
    }
    setState(() {
      _submitting = true;
      _error = null;
    });
    try {
      final res = await widget.auth.requestEmailOtp(email);
      if (!mounted) return;
      final cooldown = (res['resend_cooldown_seconds'] as num?)?.toInt() ?? 45;
      await Navigator.of(context).push(
        MaterialPageRoute<void>(
          builder: (_) => OtpVerificationScreen(
            auth: widget.auth,
            channel: OtpChannel.email,
            identifier: email,
            initialCooldownSeconds: cooldown,
          ),
        ),
      );
    } catch (e) {
      if (mounted) {
        setState(() => _error = mapMobileAuthError(e));
      }
    } finally {
      if (mounted) setState(() => _submitting = false);
    }
  }

  Future<void> _handleGoogleSignIn() async {
    setState(() {
      _googleLoading = true;
      _error = null;
      _googleStatus = null;
    });
    try {
      final res = await widget.auth.startGoogleOidc();
      if (!mounted) return;
      final url = res['authorization_url']?.toString() ?? '';
      _pendingGoogleBindingSecret = res['binding_secret']?.toString();
      if (url.isNotEmpty) {
        try {
          await _oauthChannel.invokeMethod('launchUrl', url);
          if (!mounted) return;
          setState(() {
            _googleStatus = 'Opening Google sign-in in your browser...';
          });
        } on MissingPluginException {
          if (!mounted) return;
          setState(() {
            _googleStatus = 'Google sign-in ready.';
          });
        }
      } else {
        setState(() {
          _googleStatus = 'Google OIDC authorization ready.';
        });
      }
    } catch (e) {
      if (mounted) {
        setState(() => _error = mapMobileAuthError(e));
      }
    } finally {
      if (mounted) setState(() => _googleLoading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: ArthaColors.background,
      body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(20),
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 440),
              child: Card(
                child: Padding(
                  padding: const EdgeInsets.all(24),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      const Center(child: ArthaLogo(size: 56)),
                      const SizedBox(height: 18),
                      const Text(
                        'Sign in to ARTHA',
                        textAlign: TextAlign.center,
                        style: TextStyle(
                          fontSize: 19,
                          fontWeight: FontWeight.w700,
                          color: ArthaColors.textPrimary,
                        ),
                      ),
                      const SizedBox(height: 4),
                      Text(
                        'API: ${widget.auth.api.baseUrl}',
                        textAlign: TextAlign.center,
                        style: const TextStyle(
                          fontSize: 11,
                          color: ArthaColors.textSecondary,
                        ),
                      ),
                      if (widget.auth.sessionExpired) ...[
                        const SizedBox(height: 14),
                        Container(
                          padding: const EdgeInsets.all(10),
                          decoration: BoxDecoration(
                            color: const Color(0xFFFFFBEB),
                            borderRadius: BorderRadius.circular(8),
                            border: Border.all(color: const Color(0xFFFDE68A)),
                          ),
                          child: const Text(
                            'Your session expired or was revoked. Please sign in again.',
                            style: TextStyle(fontSize: 12, color: Color(0xFF92400E)),
                          ),
                        ),
                      ],
                      const SizedBox(height: 16),
                      ElevatedButton.icon(
                        onPressed:
                            (_passkeyLoading || _submitting) ? null : _handlePasskeySignIn,
                        icon: const Icon(Icons.fingerprint),
                        label: Text(
                          _passkeyLoading
                              ? 'Verifying Passkey...'
                              : 'Sign in with Passkey',
                        ),
                      ),
                      const SizedBox(height: 12),
                      SegmentedButton<_AuthMethod>(
                        showSelectedIcon: false,
                        segments: const [
                          ButtonSegment(
                            value: _AuthMethod.password,
                            label: Text('Password',
                                maxLines: 1,
                                softWrap: false,
                                style: TextStyle(fontSize: 13)),
                          ),
                          ButtonSegment(
                            value: _AuthMethod.emailOtp,
                            label: Text('Email OTP',
                                maxLines: 1,
                                softWrap: false,
                                style: TextStyle(fontSize: 13)),
                          ),
                        ],
                        selected: {_method},
                        onSelectionChanged: (sel) {
                          setState(() {
                            _method = sel.first;
                            _error = null;
                            _googleStatus = null;
                          });
                        },
                      ),
                      const SizedBox(height: 18),
                      if (_method == _AuthMethod.password) ...[
                        TextField(
                          controller: _identifierCtrl,
                          decoration: const InputDecoration(
                            labelText: 'Email Address',
                            hintText: 'you@example.com',
                          ),
                          keyboardType: TextInputType.emailAddress,
                        ),
                        const SizedBox(height: 12),
                        TextField(
                          controller: _passwordCtrl,
                          decoration: InputDecoration(
                            labelText: 'Password',
                            suffixIcon: IconButton(
                              icon: Icon(
                                _obscurePassword
                                    ? Icons.visibility_outlined
                                    : Icons.visibility_off_outlined,
                              ),
                              tooltip: _obscurePassword ? 'Show password' : 'Hide password',
                              onPressed: () =>
                                  setState(() => _obscurePassword = !_obscurePassword),
                            ),
                          ),
                          obscureText: _obscurePassword,
                        ),
                        const SizedBox(height: 16),
                        ElevatedButton(
                          onPressed: _submitting ? null : _submitPassword,
                          child: Text(_submitting
                              ? 'Signing in...'
                              : 'Sign in with ARTHA GUARD'),
                        ),
                        const SizedBox(height: 8),
                        Align(
                          alignment: Alignment.centerRight,
                          child: TextButton(
                            onPressed: _submitting
                                ? null
                                : () => setState(() {
                                      _showRecovery = !_showRecovery;
                                      _error = null;
                                    }),
                            child: Text(
                              _showRecovery
                                  ? 'Hide Passkey-Loss Recovery'
                                  : 'Lost your passkey? Use Recovery Code',
                              style: const TextStyle(fontSize: 12),
                            ),
                          ),
                        ),
                        if (_showRecovery) ...[
                          const SizedBox(height: 6),
                          TextField(
                            controller: _recoveryCodeCtrl,
                            decoration: const InputDecoration(
                              labelText: 'Single-Use Recovery Code',
                              hintText: 'XXXX-XXXX-XXXX',
                            ),
                          ),
                          const SizedBox(height: 10),
                          OutlinedButton.icon(
                            onPressed: _submitting ? null : _submitRecovery,
                            icon: const Icon(Icons.restore_outlined),
                            label: const Text('Recover Account & Revoke Lost Passkeys'),
                          ),
                        ],
                      ] else ...[
                        TextField(
                          controller: _emailOtpCtrl,
                          decoration: const InputDecoration(
                            labelText: 'Email Address',
                            hintText: 'you@example.com',
                          ),
                          keyboardType: TextInputType.emailAddress,
                        ),
                        const SizedBox(height: 16),
                        ElevatedButton(
                          onPressed: _submitting ? null : _submitEmailOtp,
                          child: Text(_submitting ? 'Sending...' : 'Send Email OTP'),
                        ),
                      ],
                      if (_error != null) ...[
                        const SizedBox(height: 12),
                        Container(
                          padding: const EdgeInsets.all(10),
                          decoration: BoxDecoration(
                            color: const Color(0xFFFEF2F2),
                            borderRadius: BorderRadius.circular(8),
                            border: Border.all(color: const Color(0xFFFECACA)),
                          ),
                          child: Text(
                            _error!,
                            style: const TextStyle(
                              fontSize: 12,
                              color: ArthaColors.danger,
                            ),
                          ),
                        ),
                      ],
                      if (_googleStatus != null) ...[
                        const SizedBox(height: 12),
                        Container(
                          padding: const EdgeInsets.all(10),
                          decoration: BoxDecoration(
                            color: const Color(0xFFEFF6FF),
                            borderRadius: BorderRadius.circular(8),
                            border: Border.all(color: ArthaColors.border),
                          ),
                          child: Text(
                            _googleStatus!,
                            style: const TextStyle(
                              fontSize: 12,
                              color: ArthaColors.primary,
                            ),
                          ),
                        ),
                      ],
                      const SizedBox(height: 16),
                      const Row(
                        children: [
                          Expanded(child: Divider()),
                          Padding(
                            padding: EdgeInsets.symmetric(horizontal: 10),
                            child: Text(
                              'OR',
                              style: TextStyle(
                                fontSize: 11,
                                color: ArthaColors.textSecondary,
                              ),
                            ),
                          ),
                          Expanded(child: Divider()),
                        ],
                      ),
                      const SizedBox(height: 14),
                      OutlinedButton(
                        style: OutlinedButton.styleFrom(
                          backgroundColor: const Color(0xFFF4F8FF),
                          side: const BorderSide(color: Color(0xFF93C5FD), width: 1.4),
                          padding: const EdgeInsets.symmetric(vertical: 13, horizontal: 16),
                          shape: RoundedRectangleBorder(
                            borderRadius: BorderRadius.circular(12),
                          ),
                        ),
                        onPressed: _googleLoading ? null : _handleGoogleSignIn,
                        child: Row(
                          mainAxisAlignment: MainAxisAlignment.center,
                          children: [
                            Container(
                              width: 24,
                              height: 24,
                              decoration: BoxDecoration(
                                color: Colors.white,
                                shape: BoxShape.circle,
                                border: Border.all(color: const Color(0xFFDBEAFE)),
                              ),
                              padding: const EdgeInsets.all(4),
                              child: const _GoogleGIcon(),
                            ),
                            const SizedBox(width: 10),
                            Text(
                              _googleLoading
                                  ? 'Connecting to Google...'
                                  : 'Continue with Google',
                              style: const TextStyle(
                                fontSize: 14,
                                fontWeight: FontWeight.w700,
                                color: ArthaColors.navy,
                              ),
                            ),
                          ],
                        ),
                      ),
                      const SizedBox(height: 14),
                      const Text(
                        'Protected by ARTHA GUARD. Tokens are stored only in Android platform-backed secure storage.',
                        textAlign: TextAlign.center,
                        style: TextStyle(
                          fontSize: 11,
                          color: ArthaColors.textSecondary,
                        ),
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

class _GoogleGIcon extends StatelessWidget {
  const _GoogleGIcon();

  @override
  Widget build(BuildContext context) {
    return CustomPaint(
      painter: _GoogleGPainter(),
      size: const Size(16, 16),
    );
  }
}

class _GoogleGPainter extends CustomPainter {
  @override
  void paint(Canvas canvas, Size size) {
    final stroke = size.width * 0.22;
    final rect = Rect.fromLTWH(
      stroke / 2,
      stroke / 2,
      size.width - stroke,
      size.height - stroke,
    );
    final paint = Paint()
      ..style = PaintingStyle.stroke
      ..strokeWidth = stroke
      ..strokeCap = StrokeCap.butt;

    // Red top arc
    paint.color = const Color(0xFFEA4335);
    canvas.drawArc(rect, -2.55, 1.85, false, paint);
    // Yellow left arc
    paint.color = const Color(0xFFFBBC05);
    canvas.drawArc(rect, 2.35, 1.38, false, paint);
    // Green bottom arc
    paint.color = const Color(0xFF34A853);
    canvas.drawArc(rect, 0.72, 1.65, false, paint);
    // Blue right arc
    paint.color = const Color(0xFF4285F4);
    canvas.drawArc(rect, -0.1, 0.85, false, paint);

    // Blue horizontal bar
    final barPaint = Paint()
      ..color = const Color(0xFF4285F4)
      ..strokeWidth = stroke
      ..strokeCap = StrokeCap.round;
    canvas.drawLine(
      Offset(size.width * 0.52, size.height * 0.5),
      Offset(size.width * 0.9, size.height * 0.5),
      barPaint,
    );
  }

  @override
  bool shouldRepaint(covariant CustomPainter oldDelegate) => false;
}
