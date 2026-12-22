export const config = {
  rewrites: [
    {
      source: '/assets/:path*',
      destination: 'https://twiggy-ai-agent.onrender.com/assets/:path*',
    },
    {
      source: '/api/:path*',
      destination: 'https://twiggy-ai-agent.onrender.com/api/:path*',
    },
    {
      source: '/genie',
      destination: 'https://twiggy-ai-agent.onrender.com/genie',
    },
    {
      source: '/genie/:path*',
      destination: 'https://twiggy-ai-agent.onrender.com/genie/:path*',
    },
  ],
};