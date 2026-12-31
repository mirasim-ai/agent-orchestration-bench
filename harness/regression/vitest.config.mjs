const tree = process.env.TREE;
export default {
  resolve: { alias: [{ find: /^#tree\//, replacement: tree + '/' }] },
  server: { fs: { strict: false } },
  cacheDir: '/tmp/vc-' + process.pid,
  test: {
    include: ['**/*.test.{ts,tsx}'],
    setupFiles: ['/tmp/rcc/setup.ts'],
    testTimeout: 8000,
    hookTimeout: 8000,
    pool: 'forks',
    minWorkers: 1,
    maxWorkers: 1,
    server: { deps: { inline: [/\/trees\//] } },
  },
};
