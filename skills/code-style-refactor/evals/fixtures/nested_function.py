# 평가용 fixture: 중첩 함수와 모듈 레벨 보조 함수가 있는 작은 모듈.
class Totals:
    def run(self, rows):
        def add(acc, row):
            return acc + row["value"]

        total = 0
        for row in rows:
            total = add(total, row)
        return total
