import type { Metadata } from "next";
import Link from "next/link";
import "./globals.css";

export const metadata: Metadata = {
 title: "PoliSpace - Emergency Response System",
 description: "Advanced Emergency Response System with AI-powered dispatch and case management",
};

export default function RootLayout({
 children,
}: {
 children: React.ReactNode;
}) {
 return (
 <html lang="en">
 <head>
 {/* Leaflet CSS for map component */}
 <link
 rel="stylesheet"
 href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"
 integrity="sha256-p4NxAoJBhIIN+hmNHrzRCf9tD/miZyoHS5obTRR9BMY="
 crossOrigin=""
 />
 </head>
 <body className="font-sans antialiased">
 <nav className="bg-gradient-to-r from-black via-gray-900 to-black border-b border-red-900/30 backdrop-blur-sm shadow-lg shadow-red-900/20">
 <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
 <div className="flex justify-between h-16">
 <div className="flex items-center">
 <Link href="/" className="flex items-center group">
 <span className="text-3xl font-bold text-red-600 group-hover:text-red-500 transition-colors"></span>
 <span className="ml-3 text-xl font-bold bg-gradient-to-r from-red-600 to-purple-600 bg-clip-text text-transparent">
 PoliSpace
 </span>
 </Link>
 </div>
 <div className="flex items-center space-x-4">
 <Link
 href="/"
 className="text-gray-300 hover:text-red-500 hover:bg-red-950/30 px-3 py-2 rounded-md text-sm font-medium transition-all duration-200"
 >
 Dashboard
 </Link>
 <a
 href="/api/docs"
 target="_blank"
 rel="noopener noreferrer"
 className="text-gray-300 hover:text-red-500 hover:bg-red-950/30 px-3 py-2 rounded-md text-sm font-medium transition-all duration-200"
 >
 API Docs
 </a>
 </div>
 </div>
 </div>
 </nav>
 <main className="min-h-screen">
 {children}
 </main>
 </body>
 </html>
 );
}
