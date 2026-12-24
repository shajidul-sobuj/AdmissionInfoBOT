import type { MetadataRoute } from "next";

export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "ভর্তি তথ্য লাগবে",
    short_name: "ভর্তি তথ্য",
    description: "বাংলাদেশের বিশ্ববিদ্যালয় ভর্তির যাচাইকৃত তারিখ, টাইমলাইন ও আপডেট।",
    lang: "bn",
    start_url: "/",
    display: "standalone",
    theme_color: "#0B6B4F",
    background_color: "#F6F8F5",
    icons: [
      { src: "/icon.png", sizes: "512x512", type: "image/png", purpose: "any" },
      { src: "/icon.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
    ],
  };
}
