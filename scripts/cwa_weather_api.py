#!/usr/bin/env python3
"""
中央氣象署自動氣象站觀測 API 串接腳本
API: O-A0003-001 (自動氣象站觀測資料)
獲取全台即時氣溫數據
"""

import os
import requests
import json
from datetime import datetime
import pandas as pd
from pathlib import Path
from dotenv import load_dotenv, find_dotenv
import certifi
import math

# 載入環境變數
load_dotenv(find_dotenv(usecwd=False))

BASE_DIR = Path(__file__).resolve().parents[1]
OUTPUTS_DIR = BASE_DIR / "outputs"
OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)

class CWAWeatherAPI:
    def __init__(self):
        self.api_key = os.getenv('CWA_API_KEY')
        self.ssl_verify = os.getenv('CWA_SSL_VERIFY', 'true').strip().lower() not in {'0', 'false', 'no', 'off'}
        self.base_url = "https://opendata.cwa.gov.tw/api/v1/rest/datastore"
        self.dataset_id = "O-A0003-001"  # 自動氣象站觀測資料
        
        if not self.api_key:
            raise ValueError("CWA_API_KEY not found in environment variables")
    
    def haversine_distance(self, lat1, lon1, lat2, lon2):
        """計算兩點間的距離（米）"""
        R = 6371000  # 地球半徑（米）
        
        lat1_rad = math.radians(lat1)
        lat2_rad = math.radians(lat2)
        delta_lat = math.radians(lat2 - lat1)
        delta_lon = math.radians(lon2 - lon1)
        
        a = (math.sin(delta_lat/2)**2 + 
             math.cos(lat1_rad) * math.cos(lat2_rad) * 
             math.sin(delta_lon/2)**2)
        c = 2 * math.atan2(math.sqrt(a), math.sqrt(1-a))
        
        return R * c
    
    def fetch_weather_data(self):
        """獲取全台自動氣象站觀測資料"""
        url = f"{self.base_url}/{self.dataset_id}"
        params = {
            'Authorization': self.api_key,
            'format': 'JSON'
        }
        
        try:
            verify = certifi.where() if self.ssl_verify else False
            response = requests.get(url, params=params, verify=verify)
            response.raise_for_status()
            return response.json()
        except requests.exceptions.SSLError as e:
            if self.ssl_verify:
                print("SSL 驗證失敗，嘗試關閉 SSL 驗證重試...")
                try:
                    response = requests.get(url, params=params, verify=False)
                    response.raise_for_status()
                    print("⚠️ 已關閉 SSL 驗證完成請求。建議在 .env 設定 CWA_SSL_VERIFY=false 以避免此提示。")
                    return response.json()
                except requests.exceptions.RequestException as e2:
                    print(f"關閉 SSL 驗證後仍失敗: {e2}")
                    return None
            else:
                print(f"API 請求失敗: {e}")
                return None
        except requests.exceptions.RequestException as e:
            print(f"API 請求失敗: {e}")
            return None
    
    def parse_temperature_data(self, data):
        """解析氣溫數據，包含兩組坐標"""
        if not data or 'records' not in data:
            return None
        
        stations = []
        records = data['records']['Station']
        
        for record in records:
            try:
                # 解析兩組坐標
                coords = record['GeoInfo']['Coordinates']
                
                # 確保有兩組坐標
                if len(coords) >= 2:
                    coord1 = coords[0]  # TWD67
                    coord2 = coords[1]  # WGS84
                    
                    # 假設兩組都是 WGS84/EPSG:4326
                    lat1 = float(coord1['StationLatitude'])
                    lon1 = float(coord1['StationLongitude'])
                    lat2 = float(coord2['StationLatitude'])
                    lon2 = float(coord2['StationLongitude'])
                    
                    # 計算距離
                    distance = self.haversine_distance(lat1, lon1, lat2, lon2)
                else:
                    lat1 = lon1 = lat2 = lon2 = None
                    distance = None
                
                station_info = {
                    'station_id': record['StationId'],
                    'station_name': record['StationName'],
                    # 第一組坐標（TWD67，當作 WGS84）
                    'latitude_1': lat1,
                    'longitude_1': lon1,
                    'coord1_name': coords[0]['CoordinateName'] if len(coords) > 0 else None,
                    # 第二組坐標（WGS84）
                    'latitude_2': lat2,
                    'longitude_2': lon2,
                    'coord2_name': coords[1]['CoordinateName'] if len(coords) > 1 else None,
                    # 距離（米）
                    'coordinate_distance': distance,
                    # 氣象資料
                    'temperature': float(record['WeatherElement']['AirTemperature']) if record['WeatherElement']['AirTemperature'] else None,
                    'humidity': float(record['WeatherElement']['RelativeHumidity']) if record['WeatherElement']['RelativeHumidity'] else None,
                    'observation_time': record['ObsTime']['DateTime'],
                    'location': record['GeoInfo']['CountyName'] + record['GeoInfo']['TownName'],
                    'weather': record['WeatherElement'].get('Weather', ''),
                    'wind_speed': float(record['WeatherElement']['WindSpeed']) if record['WeatherElement']['WindSpeed'] else None,
                    'wind_direction': float(record['WeatherElement']['WindDirection']) if record['WeatherElement']['WindDirection'] else None,
                    'air_pressure': float(record['WeatherElement']['AirPressure']) if record['WeatherElement']['AirPressure'] else None
                }
                stations.append(station_info)
            except (KeyError, ValueError, TypeError) as e:
                print(f"解析站點資料時發生錯誤 {record.get('StationId', 'Unknown')}: {e}")
                continue
        
        return stations
    
    def save_to_csv(self, stations_data, filename=None):
        """將資料儲存為 CSV 檔案"""
        if not stations_data:
            print("沒有資料可儲存")
            return
        
        if filename is None:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = OUTPUTS_DIR / f"weather_stations_{timestamp}.csv"
        
        df = pd.DataFrame(stations_data)
        df.to_csv(str(filename), index=False, encoding='utf-8-sig')
        print(f"資料已儲存至: {filename}")
        return str(filename)
    
    def get_coordinate_distance_stats(self, stations_data):
        """獲取坐標距離統計"""
        if not stations_data:
            return None
        
        distances = [s['coordinate_distance'] for s in stations_data if s['coordinate_distance'] is not None]
        
        if not distances:
            return None
        
        stats = {
            'total_stations': len(stations_data),
            'valid_distances': len(distances),
            'min_distance': min(distances),
            'max_distance': max(distances),
            'avg_distance': sum(distances) / len(distances),
            'median_distance': sorted(distances)[len(distances)//2]
        }
        
        return stats

def main():
    """主程式"""
    print("開始獲取中央氣象署自動氣象站資料...")
    
    try:
        # 初始化 API 客戶端
        cwa_api = CWAWeatherAPI()
        
        # 獲取資料
        print("正在從 CWA API 獲取資料...")
        raw_data = cwa_api.fetch_weather_data()
        
        if raw_data:
            print("成功獲取資料，正在解析...")
            
            # 解析氣溫資料
            stations_data = cwa_api.parse_temperature_data(raw_data)
            
            if stations_data:
                print(f"成功解析 {len(stations_data)} 個測站資料")
                
                # 顯示坐標距離統計
                distance_stats = cwa_api.get_coordinate_distance_stats(stations_data)
                if distance_stats:
                    print("\n=== 坐標距離統計 ===")
                    print(f"總測站數: {distance_stats['total_stations']}")
                    print(f"有效距離資料: {distance_stats['valid_distances']}")
                    print(f"最短距離: {distance_stats['min_distance']:.2f} 公尺")
                    print(f"最長距離: {distance_stats['max_distance']:.2f} 公尺")
                    print(f"平均距離: {distance_stats['avg_distance']:.2f} 公尺")
                    print(f"中位數距離: {distance_stats['median_distance']:.2f} 公尺")
                
                # 儲存資料
                csv_file = cwa_api.save_to_csv(stations_data)
                
                # 顯示前5筆資料範例
                print("\n=== 前5筆測站資料 ===")
                for i, station in enumerate(stations_data[:5]):
                    print(f"{i+1}. {station['station_name']} ({station['location']})")
                    print(f"   溫度: {station['temperature']}°C, 濕度: {station['humidity']}%")
                    print(f"   坐標1 ({station['coord1_name']}): ({station['latitude_1']}, {station['longitude_1']})")
                    print(f"   坐標2 ({station['coord2_name']}): ({station['latitude_2']}, {station['longitude_2']})")
                    print(f"   坐標距離: {station['coordinate_distance']:.2f} 公尺")
                    print(f"   觀測時間: {station['observation_time']}")
                    print()
                
            else:
                print("解析資料失敗")
        else:
            print("獲取資料失敗")
            
    except Exception as e:
        print(f"程式執行發生錯誤: {e}")

if __name__ == "__main__":
    main()
