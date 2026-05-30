import structlog
import numpy as np
from typing import List, Dict, Tuple, Any
from app.db.models import ExceptionItem, ExceptionCategory, BankTransaction
from app.services.ai.enrichment_service import EnrichmentService

try:
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.feature_extraction.text import TfidfVectorizer
except ImportError:
    pass

logger = structlog.get_logger()

class ExceptionPredictor:
    """
    Predicts resolutions for unmatched exceptions using a RandomForestClassifier.
    Learns from past manual exception resolutions per firm.
    """

    def __init__(self):
        self.vectorizer = TfidfVectorizer(max_features=100)
        self.clf = RandomForestClassifier(n_estimators=100, random_state=42)
        self.is_trained = False

    def train(self, resolved_exceptions: List[ExceptionItem]):
        """
        Train the classifier on historically resolved exceptions.
        Features: TF-IDF of raw description, amount, day of week.
        Label: resolution_notes or suggested_resolution category.
        """
        if len(resolved_exceptions) < 10:
            logger.info("not_enough_data_for_exception_predictor")
            return

        descriptions = []
        features = []
        labels = []

        for exc in resolved_exceptions:
            # We need a resolution action to learn from
            if not exc.suggested_resolution:
                continue
                
            tx = exc.bank_txn
            if not tx:
                continue

            descriptions.append(tx.raw_description or "")
            amt = float(tx.amount)
            dow = tx.transaction_date.weekday()
            
            features.append([amt, dow])
            labels.append(exc.suggested_resolution)

        if not labels:
            return

        try:
            # TF-IDF on descriptions
            text_features = self.vectorizer.fit_transform(descriptions).toarray()
            
            # Combine text and numeric features
            X = np.hstack((text_features, np.array(features)))
            y = np.array(labels)
            
            self.clf.fit(X, y)
            self.is_trained = True
            logger.info("exception_predictor_trained", samples=len(labels))
        except Exception as e:
            logger.error("exception_predictor_training_failed", error=str(e))

    def predict_resolution(self, exception: ExceptionItem) -> Dict[str, Any]:
        """
        Predict the resolution for an open exception.
        Returns the predicted action and confidence score.
        """
        if not self.is_trained or not exception.bank_txn:
            return {"predicted_resolution": None, "confidence": 0.0}

        tx = exception.bank_txn
        
        try:
            text_feature = self.vectorizer.transform([tx.raw_description or ""]).toarray()
            numeric_feature = np.array([[float(tx.amount), tx.transaction_date.weekday()]])
            
            X_new = np.hstack((text_feature, numeric_feature))
            
            prediction = self.clf.predict(X_new)[0]
            probabilities = self.clf.predict_proba(X_new)[0]
            confidence = max(probabilities)

            return {
                "predicted_resolution": prediction,
                "confidence": confidence
            }
        except Exception as e:
            logger.error("exception_predictor_inference_failed", error=str(e))
            return {"predicted_resolution": None, "confidence": 0.0}
