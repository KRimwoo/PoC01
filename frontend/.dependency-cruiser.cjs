/** docs/ARCHITECTURE.md §7: 프론트엔드 의존성 규칙 */
module.exports = {
  forbidden: [
    { name: 'no-circular', severity: 'error', from: {}, to: { circular: true } },
    {
      name: 'no-unresolvable',
      severity: 'error',
      from: {},
      to: { couldNotResolve: true },
    },
    {
      name: 'a2ui-sdk-only-in-adapter',
      comment: 'A2UI SDK는 src/a2ui/ 에서만 사용한다 (SDK 교체·버전 변경 영향 범위 제한)',
      severity: 'error',
      from: { path: '^src/', pathNot: '^src/a2ui/' },
      to: { path: 'node_modules/@a2ui/' },
    },
    {
      name: 'api-client-is-a-leaf',
      comment: 'Harness API 클라이언트는 UI 모듈에 의존하지 않는다',
      severity: 'error',
      from: { path: '^src/api/' },
      to: { path: '^src/(?!api/)' },
    },
    {
      name: 'no-imports-outside-frontend',
      comment: '서비스·Harness 코드를 직접 import하지 않는다',
      severity: 'error',
      from: { path: '^src/' },
      to: { path: '^\\.\\./' },
    },
  ],
  options: {
    doNotFollow: { path: 'node_modules' },
    tsConfig: { fileName: 'tsconfig.app.json' },
    tsPreCompilationDeps: true,
    enhancedResolveOptions: { exportsFields: ['exports'], conditionNames: ['import', 'require', 'node', 'default', 'types'] },
  },
}
