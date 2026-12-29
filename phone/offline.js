// Every guide is on the phone already in the phone version, so a saved guide needs no copy of its own.
const Offline = {can: false, has: () => false, stale: () => false, keep: async () => false, drop: async () => {}, list: () => ({})};
