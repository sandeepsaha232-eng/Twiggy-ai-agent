const backend = process.env.TWIGGY_BACKEND_URL?.replace(/\/+$/, '');

if (!backend) {
  throw new Error('TWIGGY_BACKEND_URL is required');
}

export const config = {
  rewrites: [
    {
      source: '/api/:path*',
      destination: `${backend}/api/:path*`,
    },
    {
      source: '/genie',
      destination: `${backend}/genie`,
    },
    {
      source: '/genie/:path*',
      destination: `${backend}/genie/:path*`,
    },
  ],
};