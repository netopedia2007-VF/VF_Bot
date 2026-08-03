import re
import aiohttp
import asyncio
from io import BytesIO
from PIL import Image
from info import IMAGE_FETCH, TMDB_API_KEY


def list_to_str(lst):
    if lst:
        return ", ".join(map(str, lst))
    return ""

async def fetch_image(url, size=(720, 720)):
    if not IMAGE_FETCH:
        print("Image fetching is disabled.")
        return None

    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url) as response:
                if response.status == 200:
                    content = await response.read()
                    img = Image.open(BytesIO(content))
                    img = img.resize(size, Image.LANCZOS)
                    img_byte_arr = BytesIO()
                    img.save(img_byte_arr, format='JPEG')
                    img_byte_arr.seek(0)
                    return img_byte_arr
                else:
                    print(f"Failed to fetch image: {response.status}")
    except aiohttp.ClientError as e:
        print(f"HTTP request error in fetch_image: {e}")
    except IOError as e:
        print(f"IO error in fetch_image: {e}")
    except Exception as e:
        print(f"Unexpected error in fetch_image: {e}")
    return None

async def get_movie_details(query, id=False, file=None):
    if not id:
        query = (query.strip()).lower()
        title = query
        year = re.findall(r'[1-2]\d{3}$', query, re.IGNORECASE)
        if year:
            year = list_to_str(year[:1])
            title = (query.replace(year, "")).strip()
        elif file is not None:
            year = re.findall(r'[1-2]\d{3}', file, re.IGNORECASE)
            if year:
                year = list_to_str(year[:1]) 
        else:
            year = None
            
        search_url = f"https://api.themoviedb.org/3/search/multi?api_key={TMDB_API_KEY}&query={title}"
        if year:
            search_url += f"&year={year}"
            
        async with aiohttp.ClientSession() as session:
            async with session.get(search_url) as response:
                if response.status != 200:
                    return None
                data = await response.json()
                results = data.get("results", [])
                
        if not results:
            return None
            
        filtered = [res for res in results if res.get('media_type') in ['movie', 'tv']]
        if not filtered:
            filtered = results
            
        tmdb_id = filtered[0].get("id")
        media_type = filtered[0].get("media_type", "movie")
    else:
        query = str(query)
        if ":" in query:
            media_type, tmdb_id = query.split(":")
        else:
            media_type = "movie"
            tmdb_id = query

    details_url = f"https://api.themoviedb.org/3/{media_type}/{tmdb_id}?api_key={TMDB_API_KEY}&append_to_response=credits"
    async with aiohttp.ClientSession() as session:
        async with session.get(details_url) as response:
            if response.status != 200:
                if media_type == "movie":
                    details_url = f"https://api.themoviedb.org/3/tv/{tmdb_id}?api_key={TMDB_API_KEY}&append_to_response=credits"
                    async with session.get(details_url) as tv_response:
                        if tv_response.status != 200:
                            return None
                        movie = await tv_response.json()
                        media_type = "tv"
                else:
                    return None
            else:
                movie = await response.json()

    title = movie.get("title") or movie.get("name")
    
    release_date = movie.get("release_date") or movie.get("first_air_date") or "N/A"
    year = release_date.split("-")[0] if release_date != "N/A" else "N/A"
    
    plot = movie.get("overview") or ""
    if plot and len(plot) > 800:
        plot = plot[0:800] + "..."
        
    poster_path = movie.get("poster_path")
    poster_url = f"https://image.tmdb.org/t/p/original{poster_path}" if poster_path else None
    
    credits = movie.get("credits", {})
    cast_list = [actor.get("name") for actor in credits.get("cast", [])[:5]]
    crew_list = credits.get("crew", [])
    director = [member.get("name") for member in crew_list if member.get("job") == "Director"]
    writer = [member.get("name") for member in crew_list if member.get("department") == "Writing"]
    producer = [member.get("name") for member in crew_list if member.get("job") == "Producer"]
    
    genres = [g.get("name") for g in movie.get("genres", [])]

    return {
        'title': title,
        'votes': movie.get('vote_count'),
        "aka": "N/A", 
        "seasons": movie.get("number_of_seasons", "N/A"),
        "box_office": movie.get('revenue', "N/A"),
        'localized_title': title,
        'kind': media_type,
        "imdb_id": movie.get("imdb_id", ""),
        "cast": list_to_str(cast_list),
        "runtime": list_to_str([movie.get("runtime")] if movie.get("runtime") else []),
        "countries": list_to_str([c.get("name") for c in movie.get("production_countries", [])]),
        "certificates": "N/A", 
        "languages": list_to_str([l.get("english_name") for l in movie.get("spoken_languages", [])]),
        "director": list_to_str(director),
        "writer": list_to_str(writer),
        "producer": list_to_str(producer),
        "composer": "N/A",
        "cinematographer": "N/A",
        "music_team": "N/A",
        "distributors": list_to_str([c.get("name") for c in movie.get("production_companies", [])]),
        'release_date': release_date,
        'year': year,
        'genres': list_to_str(genres),
        'poster_url': poster_url,
        'plot': plot,
        'rating': str(movie.get("vote_average", "")),
        'url': f'https://www.themoviedb.org/{media_type}/{tmdb_id}'
    }
