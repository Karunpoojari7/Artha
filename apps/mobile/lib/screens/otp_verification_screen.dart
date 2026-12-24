import 'dart:async';
import 'package:material_ui/material_ui.dart';

import '../core/auth_controller.dart';
import '../core/theme.dart';
import '../widgets/artha_logo.dart';

enum OtpChannel { email, phone }

class OtpVerificationScreen extends StatefulWidget {
  final AuthController auth;
  final OtpChannel channel;
  final String identifier;
  final int initialCooldownSeconds;

  const OtpVerificationScreen({
    super.key,
    required this.auth,
    required this.channel,
    required this.identifier,
    this.initialCooldownSeconds = 45,
  });

  @override
  State<OtpVerificationScreen> createState() => _OtpVerificationScreenState();
}

class _OtpVerificationScreenState extends State<OtpVerificationScreen> {
  final _codeCtrl = TextEditingController();
  bool _submitting = false;
  bool _resending = false;
  String? _error;
  String? _info;
  late int _cooldown;
  Timer? _timer;

  @override
  void initState() {
    super.initState();
    _cooldown = widget.initialCooldownSeconds;
    _startTimer();
  }

  void _startTimer() {
    _timer?.cancel();
    _timer = Timer.periodic(const Duration(seconds: 1), (t) {
      if (!mounted) return;
      if (_cooldown <= 0) {
        t.cancel();
      } else {
        setState(() => _cooldown -= 1);
      }
    });
  }

  @override
  void dispose() {
    _timer?.cancel();
    _codeCtrl.dispose();
    super.dispose();
  }

  Future<void> _verify() async {
    final code = _codeCtrl.text.trim();
    if (code.length < 6) {
      setState(() => _error = 'Enter the 6-digit verification code.');
      return;
    }
    setState(() {
      _submitting = true;
      _error = null;
      _info = null;
    });
    try {
      if (widget.channel == OtpChannel.email) {
        await widget.auth.verifyEmailOtp(widget.identifier, code);
      } else {
        await widget.auth.verifyPhoneOtp(widget.identifier, code);
      }
      if (mounted && Navigator.of(context).canPop()) {
        Navigator.of(context).pop();
      }
    } catch (e) {
      if (mounted) {
        setState(() => _error = mapMobileAuthError(e));
      }
    } finally {
      if (mounted) setState(() => _submitting = false);
    }
  }

  Future<void> _resend() async {
    if (_cooldown > 0 || _resending) return;
    setState(() {
      _resending = true;
      _error = null;
      _info = null;
    });
    try {
      if (widget.channel == OtpChannel.email) {
        await widget.auth.requestEmailOtp(widget.identifier);
      } else {
        await widget.auth.requestPhoneOtp(widget.identifier);
      }
      if (mounted) {
        setState(() {
          _cooldown = 45;
          _info = 'A new verification code has been requested.';
        });
        _startTimer();
      }
    } catch (e) {
      if (mounted) {
        setState(() => _error = mapMobileAuthError(e));
      }
    } finally {
      if (mounted) setState(() => _resending = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final isEmail = widget.channel == OtpChannel.email;
    return Scaffold(
      backgroundColor: ArthaColors.background,
      appBar: AppBar(
        title: Text(isEmail ? 'Verify Email Address' : 'Verify Mobile Number'),
      ),
      body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(24),
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 420),
              child: Card(
                child: Padding(
                  padding: const EdgeInsets.all(24),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      const Center(child: ArthaLogo(size: 46, showWordmark: false)),
                      const SizedBox(height: 16),
                      Text(
                        isEmail
                            ? 'Enter Email Verification Code'
                            : 'Enter Mobile Verification Code',
                        textAlign: TextAlign.center,
                        style: const TextStyle(
                          fontSize: 18,
                          fontWeight: FontWeight.w700,
                          color: ArthaColors.textPrimary,
                        ),
                      ),
                      const SizedBox(height: 8),
                      Text(
                        'We sent a 6-digit code to ${widget.identifier}.',
                        textAlign: TextAlign.center,
                        style: const TextStyle(
                          fontSize: 13,
                          color: ArthaColors.textSecondary,
                        ),
                      ),
                      const SizedBox(height: 20),
                      TextField(
                        controller: _codeCtrl,
                        keyboardType: TextInputType.number,
                        maxLength: 6,
                        textAlign: TextAlign.center,
                        style: const TextStyle(
                          fontSize: 22,
                          fontWeight: FontWeight.w700,
                          letterSpacing: 8,
                        ),
                        decoration: const InputDecoration(
                          labelText: '6-Digit OTP',
                          hintText: '000000',
                          counterText: '',
                        ),
                      ),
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
                                fontSize: 12.5, color: ArthaColors.danger),
                          ),
                        ),
                      ],
                      if (_info != null) ...[
                        const SizedBox(height: 12),
                        Text(
                          _info!,
                          textAlign: TextAlign.center,
                          style: const TextStyle(
                              fontSize: 12.5, color: ArthaColors.success),
                        ),
                      ],
                      const SizedBox(height: 20),
                      ElevatedButton(
                        onPressed: _submitting ? null : _verify,
                        child: Text(_submitting ? 'Verifying...' : 'Verify & Sign In'),
                      ),
                      const SizedBox(height: 12),
                      TextButton(
                        onPressed: _cooldown > 0 || _resending ? null : _resend,
                        child: Text(
                          _cooldown > 0
                              ? 'Resend code in ${_cooldown}s'
                              : 'Resend verification code',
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
