# macOS release notes

The native build script creates an unsigned `ImageDesk.app` and wraps it in
`dist/release/ImageDesk.dmg`. ImageMagick remains an external prerequisite.

For distribution outside a controlled environment, sign the app with a
Developer ID Application certificate and hardened runtime, then notarize and
staple the DMG with Apple `notarytool`. Set `CODE_SIGN_IDENTITY` to the
certificate identity before building to sign the app. Notarization requires
Apple credentials and is intentionally a separate release-owner step; an
unsigned build may be blocked or warned on by Gatekeeper.
