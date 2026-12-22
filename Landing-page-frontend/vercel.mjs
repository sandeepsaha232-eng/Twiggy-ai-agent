export const config = {
  rewrites: [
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