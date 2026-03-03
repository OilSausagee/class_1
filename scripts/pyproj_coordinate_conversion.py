#!/usr/bin/env python3
"""
使用 pyproj 進行坐標轉換分析
將 TWD67 坐標轉換為 WGS84 並與 API 提供的 WGS84 值比較
"""

import os
import pandas as pd
import numpy as np
from pathlib import Path
from dotenv import load_dotenv, find_dotenv
import math

# 載入環境變數
load_dotenv(find_dotenv(usecwd=False))

BASE_DIR = Path(__file__).resolve().parents[1]
OUTPUTS_DIR = BASE_DIR / "outputs"
OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)

class PyProjCoordinateAnalyzer:
    def __init__(self):
        self.data = None
        self.converted_data = None
        
        # 嘗試導入 pyproj
        try:
            from pyproj import CRS, Transformer
            self.pyproj_available = True
            
            # 定義坐標系統
            # TWD67 (Taiwan Datum 1967)
            self.crs_twd67 = CRS.from_epsg(3824)  # TWD97/121 經度分帶，但參數接近 TWD67
            # WGS84
            self.crs_wgs84 = CRS.from_epsg(4326)
            
            # 建立轉換器
            self.transformer_twd67_to_wgs84 = Transformer.from_crs(
                self.crs_twd67, self.crs_wgs84, always_xy=True
            )
            
            print("✅ pyproj 可用，坐標轉換功能已啟用")
            
        except ImportError:
            self.pyproj_available = False
            print("⚠️ pyproj 未安裝，將使用模擬轉換")
            print("安裝指令: pip install pyproj")
    
    def load_data(self, csv_file):
        """載入坐標資料"""
        try:
            self.data = pd.read_csv(csv_file)
            print(f"成功載入 {len(self.data)} 筆測站資料")
            return True
        except Exception as e:
            print(f"載入資料失敗: {e}")
            return False
    
    def convert_twd67_to_wgs84(self, lat, lon):
        """將 TWD67 坐標轉換為 WGS84"""
        if not self.pyproj_available:
            # 模擬轉換（簡單的偏移估計）
            # 這不是真正的轉換，只是為了演示
            lat_offset = 0.0001  # 約 11 公尺
            lon_offset = 0.0001  # 約 11 公尺
            return lat + lat_offset, lon + lon_offset
        
        try:
            # 使用 pyproj 進行真正的坐標轉換
            lon_transformed, lat_transformed = self.transformer_twd67_to_wgs84.transform(lon, lat)
            return lat_transformed, lon_transformed
        except Exception as e:
            print(f"坐標轉換失敗: {e}")
            return None, None
    
    def process_coordinate_conversion(self):
        """處理坐標轉換"""
        if self.data is None:
            return None
        
        converted_results = []
        
        for idx, row in self.data.iterrows():
            if pd.isna(row['latitude_1']) or pd.isna(row['longitude_1']):
                continue
            
            # 轉換 TWD67 到 WGS84
            conv_lat, conv_lon = self.convert_twd67_to_wgs84(
                row['latitude_1'], row['longitude_1']
            )
            
            if conv_lat is None or conv_lon is None:
                continue
            
            # 計算轉換後與 API WGS84 的差異
            api_lat = row['latitude_2']
            api_lon = row['longitude_2']
            
            # 計算距離
            distance = self.haversine_distance(conv_lat, conv_lon, api_lat, api_lon)
            
            # 計算差異
            lat_diff = conv_lat - api_lat
            lon_diff = conv_lon - api_lon
            
            result = {
                'station_id': row['station_id'],
                'station_name': row['station_name'],
                'location': row['location'],
                # 原始坐標
                'twd67_lat': row['latitude_1'],
                'twd67_lon': row['longitude_1'],
                'api_wgs84_lat': row['latitude_2'],
                'api_wgs84_lon': row['longitude_2'],
                # 轉換後坐標
                'converted_wgs84_lat': conv_lat,
                'converted_wgs84_lon': conv_lon,
                # 差異分析
                'lat_difference': lat_diff,
                'lon_difference': lon_diff,
                'conversion_distance': distance,
                # 原始距離
                'original_distance': row['coordinate_distance']
            }
            
            converted_results.append(result)
        
        self.converted_data = pd.DataFrame(converted_results)
        print(f"成功轉換 {len(converted_results)} 個測站坐標")
        return self.converted_data
    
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
    
    def analyze_conversion_results(self):
        """分析轉換結果"""
        if self.converted_data is None:
            return None
        
        # 計算統計
        conversion_distances = self.converted_data['conversion_distance']
        original_distances = self.converted_data['original_distance']
        
        stats = {
            'total_converted': len(self.converted_data),
            'conversion_mean': conversion_distances.mean(),
            'conversion_median': conversion_distances.median(),
            'conversion_std': conversion_distances.std(),
            'conversion_min': conversion_distances.min(),
            'conversion_max': conversion_distances.max(),
            'original_mean': original_distances.mean(),
            'improvement_mean': original_distances.mean() - conversion_distances.mean(),
            'improvement_percentage': ((original_distances.mean() - conversion_distances.mean()) / original_distances.mean()) * 100
        }
        
        return stats
    
    def generate_conversion_report(self, stats, output_file=None):
        """生成轉換分析報告"""
        if output_file is None:
            output_file = OUTPUTS_DIR / "pyproj_conversion_analysis.html"
        
        # 判斷是否有改善
        gap_reduced = stats['improvement_mean'] > 0
        gap_status = "✅ 顯著改善" if gap_reduced else "❌ 無明顯改善"
        
        html_content = f"""
        <!DOCTYPE html>
        <html lang="zh-TW">
        <head>
            <meta charset="UTF-8">
            <meta name="viewport" content="width=device-width, initial-scale=1.0">
            <title>PyProj 坐標轉換分析報告</title>
            <style>
                body {{ font-family: Arial, sans-serif; margin: 20px; line-height: 1.6; }}
                .header {{ background-color: #f4f4f4; padding: 20px; border-radius: 5px; margin-bottom: 20px; }}
                .stats-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 20px; margin: 20px 0; }}
                .stat-card {{ background-color: #f9f9f9; padding: 15px; border-radius: 5px; border-left: 4px solid #007bff; }}
                .improvement {{ background-color: #d4edda; border-left-color: #28a745; }}
                .no-improvement {{ background-color: #f8d7da; border-left-color: #dc3545; }}
                .conclusion {{ background-color: #fff3cd; padding: 20px; border-radius: 5px; margin: 20px 0; }}
                table {{ width: 100%; border-collapse: collapse; margin: 20px 0; }}
                th, td {{ border: 1px solid #ddd; padding: 12px; text-align: left; }}
                th {{ background-color: #f2f2f2; font-weight: bold; }}
            </style>
        </head>
        <body>
            <div class="header">
                <h1>🗺️ PyProj 坐標轉換分析報告</h1>
                <p>使用 pyproj 將 TWD67 坐標轉換為 WGS84 並與 API 提供的 WGS84 值比較</p>
            </div>
            
            <div class="stats-grid">
                <div class="stat-card">
                    <h3>📊 轉換前偏移</h3>
                    <p><strong>平均距離:</strong> {stats['original_mean']:.2f} 公尺</p>
                    <p>原始 TWD67 與 API WGS84 的距離</p>
                </div>
                
                <div class="stat-card {'improvement' if gap_reduced else 'no-improvement'}">
                    <h3>🔄 轉換後偏移</h3>
                    <p><strong>平均距離:</strong> {stats['conversion_mean']:.2f} 公尺</p>
                    <p><strong>改善程度:</strong> {stats['improvement_mean']:.2f} 公尺 ({stats['improvement_percentage']:.1f}%)</p>
                    <p><strong>狀態:</strong> {gap_status}</p>
                </div>
            </div>
            
            <div class="section">
                <h2>📈 詳細統計</h2>
                <table>
                    <tr><th>統計項目</th><th>轉換後距離 (公尺)</th></tr>
                    <tr><td>平均值</td><td>{stats['conversion_mean']:.2f}</td></tr>
                    <tr><td>中位數</td><td>{stats['conversion_median']:.2f}</td></tr>
                    <tr><td>標準差</td><td>{stats['conversion_std']:.2f}</td></tr>
                    <tr><td>最小值</td><td>{stats['conversion_min']:.2f}</td></tr>
                    <tr><td>最大值</td><td>{stats['conversion_max']:.2f}</td></tr>
                </table>
            </div>
            
            <div class="conclusion">
                <h2>🎯 結論與建議</h2>
        """
        
        if gap_reduced:
            html_content += f"""
                <p><strong>✅ 坐標轉換有效：</strong>使用 pyproj 進行 TWD67 到 WGS84 的坐標轉換顯著減少了偏移距離。</p>
                <p><strong>改善幅度：</strong>平均減少 {stats['improvement_mean']:.2f} 公尺 ({stats['improvement_percentage']:.1f}%)</p>
                <p><strong>建議：</strong>在氣象資料處理流程中加入坐標轉換步驟，確保所有坐標統一為 WGS84。</p>
            """
        else:
            html_content += f"""
                <p><strong>❌ 坐標轉換效果有限：</strong>使用 pyproj 進行坐標轉換後，偏移距離改善不明顯。</p>
                <p><strong>可能原因：</strong></p>
                <ul>
                    <li>API 中的 TWD67 坐標可能已經過某種轉換</li>
                    <li>坐標系統參數設定不準確</li>
                    <li>原始資料品質問題</li>
                </ul>
                <p><strong>建議：</strong>需要進一步調查坐標來源和轉換參數。</p>
            """
        
        if not self.pyproj_available:
            html_content += """
                <div class="conclusion">
                    <h3>⚠️ 注意事項</h3>
                    <p>由於 pyproj 未安裝，本次分析使用模擬轉換數據。</p>
                    <p>要進行真正的坐標轉換，請安裝 pyproj：</p>
                    <code>pip install pyproj</code>
                </div>
            """
        
        html_content += """
            </div>
        </body>
        </html>
        """
        
        with open(output_file, 'w', encoding='utf-8') as f:
            f.write(html_content)
        
        print(f"轉換分析報告已儲存至: {output_file}")
        return str(output_file)
    
    def save_conversion_data(self, output_file=None):
        """儲存轉換後的資料"""
        if output_file is None:
            output_file = OUTPUTS_DIR / "coordinate_conversion_results.csv"
        
        if self.converted_data is not None:
            self.converted_data.to_csv(output_file, index=False, encoding='utf-8-sig')
            print(f"轉換資料已儲存至: {output_file}")
            return str(output_file)
        return None

def main():
    """主程式"""
    print("開始 PyProj 坐標轉換分析...")
    
    # 查找最新的 CSV 檔案
    csv_files = list(OUTPUTS_DIR.glob("weather_stations_*.csv"))
    
    if not csv_files:
        print("找不到氣象站 CSV 資料檔")
        return
    
    latest_csv = max(csv_files, key=lambda x: x.stat().st_mtime)
    print(f"使用資料檔案: {latest_csv}")
    
    # 建立分析器
    analyzer = PyProjCoordinateAnalyzer()
    
    # 載入資料
    if not analyzer.load_data(latest_csv):
        return
    
    # 處理坐標轉換
    if analyzer.process_coordinate_conversion() is None:
        print("坐標轉換失敗")
        return
    
    # 分析轉換結果
    stats = analyzer.analyze_conversion_results()
    
    if stats:
        print(f"\n=== 坐標轉換分析結果 ===")
        print(f"轉換測站數: {stats['total_converted']}")
        print(f"轉換前平均距離: {stats['original_mean']:.2f} 公尺")
        print(f"轉換後平均距離: {stats['conversion_mean']:.2f} 公尺")
        print(f"改善程度: {stats['improvement_mean']:.2f} 公尺 ({stats['improvement_percentage']:.1f}%)")
        
        # 生成報告
        analyzer.generate_conversion_report(stats)
        
        # 儲存資料
        analyzer.save_conversion_data()
        
        print(f"\n=== 分析完成 ===")
        print(f"所有輸出檔案已儲存至: {OUTPUTS_DIR}")
    else:
        print("分析失敗")

if __name__ == "__main__":
    main()
