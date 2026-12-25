import type { MetadataRoute } from "next";

export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "Admission Info Lagbe?",
    short_name: "AIL",
    description: "বাংলাদেশের বিশ্ববিদ্যালয় ভর্তির যাচাইকৃত তারিখ, টাইমলাইন ও আপডেট।",
    lang: "bn",
    start_url: "/",
    display: "standalone",
    theme_color: "#0d3b61",
    background_color: "#f6f4ee",
    icons: [
      { src: "/icon.png", sizes: "512x512", type: "image/png", purpose: "any" },
      { src: "/icon.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
    ],
  };
}
