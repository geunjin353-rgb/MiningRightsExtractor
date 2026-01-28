#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
광업권 PDF 데이터 추출 프로그램
- 채굴원부와 광업출원상황표 두 가지 형식 지원
"""

import pdfplumber
import pandas as pd
import re
from pathlib import Path
from typing import Dict, List, Optional


class MiningRightsExtractor:
    """광업권 데이터 추출 클래스"""
    
    def __init__(self):
        self.data_fields = [
            '파일명', '지적', '등록번호', '등록일자', '소멸일자', '등록광종',
            '출원일자', '출원번호', '출원광종', '출원인', '광업권자', '채굴권자'
        ]
    
    def extract_from_pdf(self, pdf_path: str) -> List[Dict]:
        """PDF에서 데이터 추출 (메인 함수)"""
        with pdfplumber.open(pdf_path) as pdf:
            # 첫 페이지 텍스트로 PDF 타입 판별
            first_page_text = pdf.pages[0].extract_text()
            
            if '광 업 채 굴 원 부' in first_page_text or '채 굴 권' in first_page_text:
                # 채굴원부 형식
                return [self._extract_from_chaekulwonbu(pdf, pdf_path)]
            elif '광구 및 광업출원상황표' in first_page_text or '광구 및 광업출원카드' in first_page_text:
                # 광업출원상황표 형식
                return self._extract_from_status_table(pdf, pdf_path)
            else:
                print(f"⚠ 알 수 없는 PDF 형식: {Path(pdf_path).name}")
                return []
    
    def _extract_from_chaekulwonbu(self, pdf, pdf_path: str) -> Dict:
        """채굴원부에서 데이터 추출"""
        data = self._init_data_dict(pdf_path)
        
        full_text = ""
        for page in pdf.pages:
            full_text += page.extract_text() + "\n"
        
        # 등록번호 추출 (첫 페이지 상단)
        match = re.search(r'등록번호\s+제\s*(\d+)\s*호', full_text)
        if match:
            data['등록번호'] = match.group(1)
        
        # 채굴권 표시번호 1에서 정보 추출
        self._extract_chaekulkwon_info(full_text, data)
        
        # 소유권(갑구)에서 가장 마지막 등록권리자 추출 (현재 광업권자)
        self._extract_last_owner(full_text, data)
        
        return data
    
    def _extract_chaekulkwon_info(self, text: str, data: Dict):
        """채굴권 섹션에서 정보 추출"""
        # 표시번호 1의 정보 추출
        # 지적 (예: 영춘 107호)
        match = re.search(r'표시번호\s+접수\s+소재지\s+광업지적\s+광종명.*?\n1\s+\d{4}년\d{1,2}월\d{1,2}일.*?영춘\s*(\d+)호', text, re.DOTALL)
        if match:
            data['지적'] = f"영춘 {match.group(1)}호"
        else:
            # 다른 패턴 시도
            match = re.search(r'영춘\s*(\d+)호', text)
            if match:
                data['지적'] = f"영춘 {match.group(1)}호"
        
        # 등록일자
        match = re.search(r'1\s+(\d{4})년(\d{1,2})월(\d{1,2})일.*?광업지적.*?(\d{4})년(\d{1,2})월(\d{1,2})일', text, re.DOTALL)
        if match:
            data['등록일자'] = f"{match.group(4)}-{match.group(5).zfill(2)}-{match.group(6).zfill(2)}"
        
        # 등록광종
        match = re.search(r'광종명\s+면적.*?\n1\s+.*?(\S+)\s+\d+\s*ha', text, re.DOTALL)
        if match:
            data['등록광종'] = match.group(1).strip()
    
    def _extract_last_owner(self, text: str, data: Dict):
        """소유권(갑구)에서 마지막 등록권리자 추출"""
        # 갑구 섹션 찾기
        gapgu_match = re.search(r'\[\s*갑\s*구\s*\](.*?)(?:\[\s*을\s*구\s*\]|$)', text, re.DOTALL)
        if not gapgu_match:
            return
        
        gapgu_text = gapgu_match.group(1)
        
        # 모든 순위번호와 등록권리자 찾기 (부기 제외)
        # 패턴: 숫자 (순위번호) + 날짜 + 제XXXX호 + ... + 등록권리자
        pattern = r'(\d+)\s+\d{4}년\d{1,2}월\d{1,2}일.*?등록권리자\s+(.*?)(?=\d{4}년\d{1,2}월\d{1,2}일|\n\d+\s*부|--이\s*하|$)'
        
        matches = list(re.finditer(pattern, gapgu_text, re.DOTALL))
        
        if matches:
            # 가장 마지막 매치의 등록권리자 추출
            last_match = matches[-1]
            owner_text = last_match.group(2).strip()
            
            # 여러 줄에 걸쳐 있을 수 있으므로 정리
            # 주소와 회사명/이름 추출
            lines = [line.strip() for line in owner_text.split('\n') if line.strip()]
            if lines:
                # 마지막 유효한 라인이 회사명/이름
                for line in reversed(lines):
                    if line and not line.startswith('부기') and '등록일' not in line:
                        # 괄호 안의 사업자번호 제거
                        cleaned = re.sub(r'\(\d{6}-\*+\)', '', line)
                        cleaned = re.sub(r'\(\d+-\*+\)', '', cleaned)
                        data['광업권자'] = cleaned.strip()
                        break
    
    def _extract_from_status_table(self, pdf, pdf_path: str) -> List[Dict]:
        """광업출원상황표에서 데이터 추출 (여러 카드)"""
        results = []
        full_text = ""
        
        for page in pdf.pages:
            full_text += page.extract_text() + "\n"
        
        # 각 카드 분리 (광구 및 광업출원카드 또는 광구 및 광업출원상황표로 구분)
        cards = re.split(r'광구 및 광업출원(?:카드|상황표)', full_text)
        
        for card in cards[1:]:  # 첫 번째는 빈 문자열이므로 제외
            data = self._init_data_dict(pdf_path)
            
            # 지적 추출
            match = re.search(r'호명\s+지적\s+(\d+)\s*호', card)
            if match:
                data['지적'] = f"{match.group(1)}호"
            
            # 등록 섹션에서 정보 추출
            reg_match = re.search(
                r'등록\s+등록일자:\s*(\d{4}-\d{2}-\d{2})?\s*등록번호:\s*(\d+)?\s*등록면적:\s*(\d+)?ha\s*소멸일자:\s*(\d{4}-\d{2}-\d{2})?\s*등록광종:\s*(\S+)?\s*소멸사유:',
                card
            )
            
            if reg_match:
                if reg_match.group(1):
                    data['등록일자'] = reg_match.group(1)
                if reg_match.group(2):
                    data['등록번호'] = reg_match.group(2)
                if reg_match.group(4):
                    data['소멸일자'] = reg_match.group(4)
                if reg_match.group(5):
                    data['등록광종'] = reg_match.group(5).strip()
            
            # 출원 섹션에서 정보 추출
            app_match = re.search(
                r'출원\s+출원일자:\s*(\d{4}-\d{2}-\d{2})?\s*출원번호:\s*(\S+)?\s*출원광종:\s*\(\s*(\S+)?\s*\)\s*출\s*원\s*인:\s*(\S+)?',
                card
            )
            
            if app_match:
                if app_match.group(1):
                    data['출원일자'] = app_match.group(1)
                if app_match.group(2) and app_match.group(2).strip():
                    data['출원번호'] = app_match.group(2).strip()
                if app_match.group(3):
                    data['출원광종'] = app_match.group(3).strip()
                if app_match.group(4):
                    data['출원인'] = app_match.group(4).strip()
            
            # 데이터가 있는 경우만 추가
            if data['지적'] or data['등록번호']:
                results.append(data)
        
        return results
    
    def _init_data_dict(self, pdf_path: str) -> Dict:
        """빈 데이터 딕셔너리 초기화"""
        return {
            '파일명': Path(pdf_path).name,
            '지적': None,
            '등록번호': None,
            '등록일자': None,
            '소멸일자': None,
            '등록광종': None,
            '출원일자': None,
            '출원번호': None,
            '출원광종': None,
            '출원인': None,
            '광업권자': None,
            '채굴권자': None
        }
    
    def process_folder(self, pdf_folder: str, output_excel: str) -> pd.DataFrame:
        """폴더 내 모든 PDF 처리"""
        all_data = []
        pdf_files = list(Path(pdf_folder).glob('*.pdf'))
        
        print(f"\n{'='*60}")
        print(f"총 {len(pdf_files)}개의 PDF 파일 처리 시작")
        print(f"{'='*60}\n")
        
        for idx, pdf_file in enumerate(pdf_files, 1):
            print(f"[{idx}/{len(pdf_files)}] 처리 중: {pdf_file.name}")
            
            try:
                results = self.extract_from_pdf(str(pdf_file))
                all_data.extend(results)
                print(f"  ✓ 완료 - {len(results)}개 레코드 추출")
            except Exception as e:
                print(f"  ✗ 오류: {e}")
        
        # DataFrame 생성
        df = pd.DataFrame(all_data)
        
        # 컬럼 순서 정렬
        df = df[self.data_fields]
        
        # 엑셀로 저장
        df.to_excel(output_excel, index=False, engine='openpyxl')
        
        print(f"\n{'='*60}")
        print(f"✓ 완료! {output_excel} 파일이 생성되었습니다.")
        print(f"총 {len(all_data)}개의 데이터가 추출되었습니다.")
        print(f"{'='*60}\n")
        
        return df


def main():
    """메인 함수"""
    import sys
    
    # 명령줄 인자로 폴더 경로 받기
    if len(sys.argv) > 1:
        pdf_folder = sys.argv[1]
    else:
        pdf_folder = "/mnt/user-data/uploads"
    
    output_file = "/mnt/user-data/outputs/광업권_데이터_추출결과.xlsx"
    
    # 추출기 생성
    extractor = MiningRightsExtractor()
    
    # PDF 파일 찾기
    pdf_files = list(Path(pdf_folder).glob('*.pdf'))
    
    if not pdf_files:
        print(f"⚠ {pdf_folder} 폴더에 PDF 파일이 없습니다.")
        print("사용법: python mining_rights_extractor.py [PDF폴더경로]")
        return pd.DataFrame()
    
    # 각 파일 처리
    all_data = []
    print(f"\n{'='*60}")
    print(f"총 {len(pdf_files)}개의 PDF 파일 처리 시작")
    print(f"{'='*60}\n")
    
    for idx, pdf_file in enumerate(pdf_files, 1):
        print(f"[{idx}/{len(pdf_files)}] 처리 중: {pdf_file.name}")
        
        try:
            results = extractor.extract_from_pdf(str(pdf_file))
            all_data.extend(results)
            print(f"  ✓ 완료 - {len(results)}개 레코드 추출")
        except Exception as e:
            print(f"  ✗ 오류: {e}")
    
    # DataFrame 생성
    if all_data:
        df = pd.DataFrame(all_data)
        df = df[extractor.data_fields]
        
        # outputs 디렉토리 생성
        Path("/mnt/user-data/outputs").mkdir(parents=True, exist_ok=True)
        
        df.to_excel(output_file, index=False, engine='openpyxl')
        
        print(f"\n{'='*60}")
        print(f"✓ 완료! {output_file} 파일이 생성되었습니다.")
        print(f"총 {len(all_data)}개의 데이터가 추출되었습니다.")
        print(f"{'='*60}\n")
        
        result_df = df
    else:
        print("\n⚠ 추출된 데이터가 없습니다.")
        result_df = pd.DataFrame()
    
    # 결과 미리보기
    print("\n추출된 데이터 미리보기:")
    print("="*80)
    pd.set_option('display.max_columns', None)
    pd.set_option('display.width', None)
    print(result_df.to_string(index=False))
    
    return result_df


if __name__ == "__main__":
    main()