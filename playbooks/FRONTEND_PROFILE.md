# Frontend design and verification

1. **Ownership**
   - Route UI work through the quota policy. Choose a different model to review it.
2. **Inputs**
   - Read the project design guide and check existing patterns for tokens, type, spacing, motion and voice.
3. **Primitives**
   - Reuse existing accessible components.
   - Use the existing icon set: Lucide on web, Tabler on React Native, SF Symbols on Apple.
   - Components are implementation primitives. Distinctive design comes from DESIGN.md tokens, layout, type and motion.
4. **Mandatory visual verification:** for any change that alters rendered UI beyond a copy edit, do all of these.
   - Screenshot each affected screen at 375 px and at desktop width, in light and dark mode. On Apple platforms, capture
     the device size classes instead.
   - Check keyboard focus order and visible focus.
   - Run an accessibility check: axe through Playwright, the Chrome DevTools MCP accessibility tree, or a VoiceOver or
     Accessibility Inspector pass on Apple.
   - Compare against DESIGN.md tokens.
   - A model that did not implement the change reviews the evidence.
5. **Tools for that verification, in order:**
   - The project's own Playwright or UI tests, then T3 `preview_*` tools for interactive inspection, then Chrome DevTools
     MCP for traces, Lighthouse and the a11y tree.
   - Mobile uses the T3 device tools.
6. **Specialised libraries:** add one only when the product needs it, with a size and license check in the plan.
