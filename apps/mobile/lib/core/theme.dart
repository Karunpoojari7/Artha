import 'package:material_ui/material_ui.dart';

class ArthaColors {
  // Approved ARTHA Ocean Breeze Design System
  static const primary = Color(0xFF0B3D91);
  static const secondary = Color(0xFF3BA7F2);
  static const accent = Color(0xFF7FE7D6);
  static const background = Color(0xFFE8F6FF);
  static const surface = Color(0xFFFFFFFF);
  static const textPrimary = Color(0xFF102344);

  // Supporting semantic & neutral tokens
  static const navy = primary;
  static const blue = secondary;
  static const canvas = background;
  static const border = Color(0xFFD6E6F5);
  static const textSecondary = Color(0xFF476085);
  static const danger = Color(0xFFB91C1C);
  static const warning = Color(0xFFB45309);
  static const success = Color(0xFF047857);
}

ThemeData buildArthaTheme() {
  return ThemeData(
    useMaterial3: true,
    brightness: Brightness.light,
    scaffoldBackgroundColor: ArthaColors.background,
    colorScheme: const ColorScheme.light(
      primary: ArthaColors.primary,
      secondary: ArthaColors.secondary,
      tertiary: ArthaColors.accent,
      surface: ArthaColors.surface,
      error: ArthaColors.danger,
      onPrimary: Colors.white,
      onSecondary: Colors.white,
      onSurface: ArthaColors.textPrimary,
    ),
    textTheme: const TextTheme(
      displaySmall: TextStyle(
        color: ArthaColors.textPrimary,
        fontWeight: FontWeight.w800,
        letterSpacing: -0.5,
      ),
      headlineSmall: TextStyle(
        color: ArthaColors.textPrimary,
        fontWeight: FontWeight.w700,
      ),
      titleMedium: TextStyle(
        color: ArthaColors.textPrimary,
        fontWeight: FontWeight.w600,
      ),
      bodyMedium: TextStyle(
        color: ArthaColors.textPrimary,
      ),
      bodySmall: TextStyle(
        color: ArthaColors.textSecondary,
      ),
    ),
    appBarTheme: const AppBarTheme(
      backgroundColor: ArthaColors.primary,
      foregroundColor: Colors.white,
      elevation: 0,
      centerTitle: false,
    ),
    cardTheme: CardThemeData(
      color: ArthaColors.surface,
      elevation: 0,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(14),
        side: const BorderSide(color: ArthaColors.border),
      ),
    ),
    elevatedButtonTheme: ElevatedButtonThemeData(
      style: ElevatedButton.styleFrom(
        backgroundColor: ArthaColors.primary,
        foregroundColor: Colors.white,
        elevation: 0,
        padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 14),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
        textStyle: const TextStyle(fontWeight: FontWeight.w600, fontSize: 15),
      ),
    ),
    outlinedButtonTheme: OutlinedButtonThemeData(
      style: OutlinedButton.styleFrom(
        foregroundColor: ArthaColors.primary,
        side: const BorderSide(color: ArthaColors.border),
        padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 13),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
      ),
    ),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: ArthaColors.surface,
      labelStyle: const TextStyle(color: ArthaColors.textSecondary),
      border: OutlineInputBorder(
        borderRadius: BorderRadius.circular(10),
        borderSide: const BorderSide(color: ArthaColors.border),
      ),
      enabledBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(10),
        borderSide: const BorderSide(color: ArthaColors.border),
      ),
      focusedBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(10),
        borderSide: const BorderSide(color: ArthaColors.secondary, width: 1.8),
      ),
      contentPadding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
    ),
  );
}
