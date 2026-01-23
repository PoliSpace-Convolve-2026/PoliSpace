# PoliSpace Frontend

Production-grade Next.js 14 frontend for the PoliSpace Emergency Response System with TypeScript, TailwindCSS, and real-time WebSocket integration.

## Features

- ✅ **Complete Backend Integration** - All 25+ FastAPI endpoints fully implemented
- ✅ **Real-time Updates** - WebSocket support for live case updates
- ✅ **Type Safety** - Comprehensive TypeScript types matching backend schemas
- ✅ **Modern UI** - Clean, responsive design with TailwindCSS
- ✅ **Case Management** - Create, view, and manage emergency cases
- ✅ **Interactive Chat** - Real-time emergency call interface with AI responses
- ✅ **Evidence Handling** - Upload and manage case evidence with file support
- ✅ **Knowledge Graph** - Visual representation of case relationships
- ✅ **Resource Tracking** - Monitor dispatched emergency resources
- ✅ **Investigation Updates** - Track case investigation progress

## Tech Stack

- **Framework**: Next.js 14 (App Router)
- **Language**: TypeScript (strict mode)
- **Styling**: TailwindCSS
- **State Management**: React Hooks
- **API Client**: Fetch API with custom wrapper
- **WebSocket**: Native WebSocket with reconnection logic
- **Package Manager**: npm

## Installation

```bash
cd frontend
npm install
```

## Configuration

Copy the example environment file and configure the backend URLs:

```bash
cp .env.local.example .env.local
```

Edit `.env.local`:

```env
NEXT_PUBLIC_API_URL=http://localhost:8000
NEXT_PUBLIC_WS_URL=ws://localhost:8000
```

## Development

Start the development server:

```bash
npm run dev
```

The application will be available at [http://localhost:3000](http://localhost:3000)

## Production Build

Build for production:

```bash
npm run build
npm run start
```

## Architecture

### API Integration

All 25+ backend endpoints are fully integrated:

**Case Management**
- Create, list, and view cases
- Get case summaries by role
- Find similar cases

**Emergency Calls**
- Start/end emergency calls
- Send messages with AI processing
- View call transcripts and resources

**Evidence Management**
- Submit evidence with file upload
- List and download evidence files
- Track evidence metadata

**Investigation**
- View investigation updates
- Track findings and confidence scores

**Knowledge Graph**
- Visualize case relationships
- View entities and evidence connections

**Real-time WebSocket**
- Live case updates
- Resource allocation notifications
- LLM thinking indicators

### Project Structure

```
frontend/
├── app/                    # Next.js App Router pages
├── components/            # React components
├── hooks/                 # Custom React hooks
├── lib/                   # Types and utilities
├── services/              # API and WebSocket clients
└── public/                # Static assets
```

## UI Features

### Dashboard
- View all emergency cases
- Create new cases
- Filter and search cases
- Real-time case updates

### Case Detail Page
Comprehensive tabbed interface:

1. **Chat** - Interactive emergency call interface
2. **Evidence** - Upload and manage evidence
3. **Investigation** - Track investigation progress
4. **Resources** - Monitor dispatched units
5. **Knowledge Graph** - Visual case relationships

## Development Tips

### Adding New Features

1. Add TypeScript types in `lib/types.ts`
2. Create API function in `services/api.ts`
3. Build custom hook in `hooks/`
4. Create component using the hook

### Styling

- Use TailwindCSS utility classes
- Follow dark mode pattern: `bg-white dark:bg-gray-900`
- Use consistent spacing and colors

## Backend Integration

Ensure the FastAPI backend is running:

```bash
# From the backend directory
uvicorn backend.api.main:app --reload
```

Backend should be available at `http://localhost:8000`

## Browser Support

- Chrome/Edge (latest)
- Firefox (latest)
- Safari (latest)
- Mobile browsers

## License

Same as main PoliSpace project.
